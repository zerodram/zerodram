// A long text on the neural engine and the processor together. engine.cpp includes this after hybrid.hpp.
//
// The passes of hybrid.hpp take some hundred rows through all layers. Here all rows go through a layer before the next one
// begins, so every expert is read and unpacked once, and has hundreds of rows. The neural engine only multiplies: every other
// step costs it as much as a product, since its results go through the memory. The rows go through a layer in blocks. While the
// engine multiplies one of them, the processor does the small steps for others.
#pragma once
#include "recurrence.hpp"

namespace zd {
namespace {
struct Sweep {
    using B = Bridge;
    using Sheet = B::Sheet;
    static constexpr int BLOCK = B::BLOCK, SMALL = 256, BRANCHES = Hybrid::BRANCHES,
                         SLOTS = 5, // blocks that are between the first and the last step at the same time
                         SOME = 32; // rows that a thread takes at once
    enum { HOME = 100, INPUT, DOWN, MIDDLE, UP, RAW, MIXED, OUT, TABLE, WORDS }; // what a sheet is for

    // A matrix in the memory of the engine. It multiplies with at most B::INNER inputs at once, so there can be parts.
    struct Table {
        const Sheet* w = nullptr;
        int parts = 1, columns = 0;
        std::vector<float> scale, bias; // of the columns of the result
    };

    // Work of the processor for a block. It returns the number of the engine's job that the next step waits for.
    struct Step {
        bool serial; // the blocks must come one after the other
        std::function<int64_t(int)> run;
    };

    // Memory in place of experts.
    struct Loan {
        Store* const store;
        size_t bytes = 0;
        explicit Loan(Store* s) : store(s) {}
        void more(size_t count) {
            need(!store || store->lend(count, Store::ROWS), "no memory for a long text");
            bytes += count;
        }
        ~Loan() {
            if (store && bytes) store->give(bytes, Store::ROWS);
        }
    };

    Hybrid& all;
    Hybrid part; // the rows of a block, for what the processor computes alone
    zd_model& m;
    Scratch& z;
    Bridge& net;
    const int D, n, blocks, rank;
    const int32_t* const cancel;
    std::vector<const Sheet*> home, input; // of the blocks: the branches, divided by their size, and what a block of the network gets
    std::vector<float> size, after;        // [n][4]: of the branches, and what each gets of a result
    std::vector<float> middle, grow, unit; // [n]: what the inputs of the products were divided by
    std::vector<int> pick;
    std::vector<float> share;
    Map sums, room, copy; // [n][D]: what the experts return. Rows of `part`. Its branches
    int kept = 0;         // rows with a result
    std::unique_ptr<Recurrence> river;

    Sweep(Hybrid& h, const int32_t* stop)
        : all(h), part(h.m, h.z), m(h.m), z(h.z), net(*h.m.bridge()), D(h.D), n(h.n), blocks((n + BLOCK - 1) / BLOCK), rank(m.hy.rank),
          cancel(stop) {}

    ~Sweep() { net.settle(); } // before its memory goes

    // Bytes for a row, and for all that does not depend on their number.
    static size_t line(const Hybrid& h) { return size_t(h.D) * (2 * BRANCHES + 2 + 4) + size_t(h.slots) * 8 + 512; }
    static size_t fixed(const Hybrid& h) {
        const size_t wide = std::max(h.wa, size_t(BRANCHES * h.D));
        size_t w = 0;
        for (const HybridLayer& l : h.m.hybrid) {
            size_t u = 0;
            for (const Matrix& t : l.m) u += size_t(t.t.k) * size_t(t.t.panels) * R * 2;
            w = std::max(w, u);
        }
        return w + size_t(BLOCK) * (SLOTS * 2 * (size_t(BRANCHES * D4) + size_t(BRANCHES * h.D) + wide + h.wb + size_t(h.D)) + (wide + h.wb + size_t(BRANCHES * h.D)) * 4) +
               Decoder::FLEET * (size_t(Decoder::MANY) * size_t(h.D) * 4 + size_t(h.D) * size_t(h.M) * 6);
    }
    static constexpr int D4 = 512;       // more than the columns of a small product

    int rows(int b) const { return std::min(BLOCK, n - b * BLOCK); }
    int high(int b) const { return rows(b) > SMALL ? BLOCK : SMALL; }
    float16_t* state(int r, int k) const {
        const Sheet& s = *home[size_t(r / BLOCK)];
        return B::row(s, k * (s.rows / BRANCHES) + r % BLOCK);
    }

    // f(row of the text, row of the block).
    template <class Fn> void each(int b, Fn&& f) {
        const int c = rows(b), from = b * BLOCK;
        z.pool.run((c + SOME - 1) / SOME, [&](int i, int) {
            for (int r = i * SOME; r < std::min(c, (i + 1) * SOME); r++) f(from + r, r);
        });
    }

    // ------------------------------------------------------------------------------------------------ products
    // g: the inputs are not yet v n - z, so this becomes a part of the weights.
    Table table(Matrix& t, int number, const Gate* g = nullptr) {
        Table o;
        const int K = t.t.k;
        o.parts = (K + B::INNER - 1) / B::INNER;
        o.columns = t.t.panels * R;
        o.w = &net.sheet(TABLE, number, K, o.columns);
        o.scale.resize(size_t(o.columns));
        o.bias.resize(size_t(o.columns));
        const auto some = [&](int first, int last) {
            z.pool.run(last - first, [&](int i, int id) {
                const int p = first + i;
                Arena& a = z.arena[size_t(id)];
                a.unfold(t.t, p);
                float16_t level[R];
                float less[R] = {}, much[R];
                if (g)
                    std::fill_n(level, R, float16_t(1));
                else
                    B::levels(a, K, level);
                const auto at = [&](int k) { return B::row(*o.w, k) + p * R; };
                B::spread(a, K, level, [&](int k, float16_t** to) {
                    to[0] = at(k);
                    to[1] = to[0] + 16;
                });
                if (g) {
                    float square[R] = {};
                    for (int k = 0; k < K; k++) {
                        const F by = vdupq_n_f32(float(g->n[k])), zero = vdupq_n_f32(float(g->z[k]));
                        for (int d = 0; d < R; d += 4) {
                            const F v = load(at(k) + d), u = vmulq_f32(v, by);
                            vst1q_f32(less + d, vfmaq_f32(vld1q_f32(less + d), v, zero));
                            vst1q_f32(square + d, vfmaq_f32(vld1q_f32(square + d), u, u));
                        }
                    }
                    for (int d = 0; d < R; d++) much[d] = B::level(square[d] / float(o.parts));
                    for (int k = 0; k < K; k++)
                        for (int d = 0; d < R; d += 4) save(at(k) + d, vmulq_f32(load(at(k) + d), vmulq_n_f32(vld1q_f32(much + d), float(g->n[k]))));
                } else
                    for (int d = 0; d < R; d++) much[d] = float(level[d]);
                const Columns c = t.columns(p, nullptr);
                for (int d = 0; d < R; d++) {
                    const float by = float(c.scale[d]) * c.unit * B::DIGITS;
                    o.scale[size_t(p * R + d)] = by / much[d];
                    o.bias[size_t(p * R + d)] = float(c.bias[d]) * c.base - less[d] * by;
                }
            });
        };
        if (!m.feed) {
            some(0, t.t.panels);
            return o;
        }
        for (const zd::Part& p : t.part) {
            t.t.base = m.feed->take(p.piece);
            some(p.first, p.last);
            m.feed->drop(p.piece);
        }
        return o;
    }

    int64_t start(const Table& t, const Sheet& x, const Sheet& y) {
        return net.start([w = t.w, &x, &y, parts = t.parts](Neural& e) { return e.product(x, *w, y, parts); });
    }

    // A sheet of a block that others use after it.
    const Sheet& sheet(int what, int b, const Table& t) { return net.sheet(what, b % SLOTS, t.parts * high(b), t.columns); }

    // A row of the results. by: what its inputs were divided by.
    static void fetch(const Table& t, const Sheet& y, int i, float by, float* o) {
        const int step = y.rows / t.parts;
        for (int d = 0; d < t.columns; d += 4) {
            F v = load(B::row(y, i) + d);
            for (int p = 1; p < t.parts; p++) v = vaddq_f32(v, load(B::row(y, p * step + i) + d));
            vst1q_f32(o + d, vfmaq_f32(vld1q_f32(&t.bias[size_t(d)]), v, vmulq_n_f32(vld1q_f32(&t.scale[size_t(d)]), by)));
        }
    }

    // ------------------------------------------------------------------------------------------------ steps
    // Adds y to the branches of a row. They stay divided by their size, which the gates want.
    void join(int r, const float* y) {
        F square = vdupq_n_f32(0);
        for (int d = 0; d < D; d += 4) square = vfmaq_f32(square, vld1q_f32(y + d), vld1q_f32(y + d));
        const float yy = vaddvq_f32(square);
        for (int k = 0; k < BRANCHES; k++) {
            float16_t* const v = state(r, k);
            float &now = size[size_t(r * BRANCHES + k)], old = now;
            const float s = after[size_t(r * BRANCHES + k)];
            F vv[2], vy[2];
            vv[0] = vv[1] = vy[0] = vy[1] = vdupq_n_f32(0);
            for (int d = 0; d < D; d += 8)
                for (int j = 0; j < 2; j++) {
                    const F u = load(v + d + 4 * j);
                    vv[j] = vfmaq_f32(vv[j], u, u);
                    vy[j] = vfmaq_f32(vy[j], u, vld1q_f32(y + d + 4 * j));
                }
            const float all4 = old * old * vaddvq_f32(vaddq_f32(vv[0], vv[1])) + 2 * old * s * vaddvq_f32(vaddq_f32(vy[0], vy[1])) + s * s * yy;
            now = std::sqrt(std::max(all4, 0.f) / float(D) + m.h.eps);
            const F f = vdupq_n_f32(old / now), g = vdupq_n_f32(s / now);
            for (int d = 0; d < D; d += 4) save(v + d, vfmaq_f32(vmulq_f32(load(v + d), f), vld1q_f32(y + d), g));
        }
    }

    // The branches of a row from numbers of any size.
    void keep(int r, int k, const float* v) {
        const float q = part.inverse(v, D, 1.f / float(D));
        size[size_t(r * BRANCHES + k)] = 1 / q;
        float16_t* const o = state(r, k);
        for (int d = 0; d < D; d += 4) save(o + d, vmulq_n_f32(vld1q_f32(v + d), q));
    }

    // What the experts of the layer before have found, or the tokens.
    void gather(int b, int l) {
        each(b, [&](int r, int) {
            if (l) {
                join(r, results(r));
                return;
            }
            float v[B::INNER];
            try {
                all.token(all.line[size_t(r)].token, v);
            } catch (...) {
                all.broken = true;
                return;
            }
            for (int k = 0; k < BRANCHES; k++) keep(r, k, v);
        });
        need(!all.broken, "the weight file is damaged or cannot be read");
    }

    float* results(int r) const { return reinterpret_cast<float*>(sums.p) + size_t(r) * size_t(D); }

    // A gate: looks at the branches, and says how much each number counts. See Hybrid::look.
    int64_t look(int b, const Table& down) { return start(down, *home[size_t(b)], sheet(DOWN, b, down)); }

    int64_t decide(int b, const Table& down, const Table& up) {
        const Sheet &y = sheet(DOWN, b, down), &to = net.sheet(MIDDLE, b % SLOTS, high(b), rank);
        each(b, [&](int r, int i) {
            float v[D4];
            fetch(down, y, i, 1, v);
            const F s = sigmoid(vld1q_f32(v + rank));
            vst1q_f32(&after[size_t(r) * BRANCHES], vaddq_f32(s, s));
            for (int d = 0; d < rank; d += 4) vst1q_f32(v + d, silu(vld1q_f32(v + d)));
            const float u = middle[size_t(r)] = B::size(v, rank);
            B::half(v, rank, 1 / u, B::row(to, i));
        });
        return start(up, to, sheet(UP, b, up));
    }

    // The sum of the branches with these weights becomes the input of the next block of the network. l: before its experts.
    int64_t blend(int b, const Gate& f, const Table& up, const Table& next, const Sheet& y, int l = -1) {
        const Sheet &u = sheet(UP, b, up), &to = *input[size_t(b)];
        each(b, [&](int r, int i) {
            float o[B::INNER];
            const float by = middle[size_t(r)];
            for (int d = 0; d < D; d += 4) vst1q_f32(o + d, vnegq_f32(load(f.s + d)));
            for (int k = 0; k < BRANCHES; k++) {
                const float16_t *g = B::row(u, i) + k * D, *w = f.w + k * D, *v = state(r, k);
                const float *s = &up.scale[size_t(k * D)], *more = &up.bias[size_t(k * D)];
                for (int d = 0; d < D; d += 4) {
                    const F e = sigmoid(vfmaq_f32(vld1q_f32(more + d), load(g + d), vmulq_n_f32(vld1q_f32(s + d), by)));
                    vst1q_f32(o + d, vfmaq_f32(vld1q_f32(o + d), vmulq_f32(e, load(v + d)), load(w + d)));
                }
            }
            const float e = grow[size_t(r)] = B::size(o, D);
            B::half(o, D, 1 / e, B::row(to, i));
        });
        if (l >= 0 && b == blocks - 1) {
            std::vector<float> last(size_t(up.columns));
            fetch(up, u, rows(b) - 1, middle[size_t(n - 1)], last.data());
            all.notice(l, last.data());
        }
        return start(next, to, y);
    }

    // The rows of a block as a pass of their own.
    void enter(int b) {
        const Hybrid::Part& q = all.part[0];
        const int from = b * BLOCK, at = all.line[size_t(from)].pos;
        part.line.assign(all.line.begin() + from, all.line.begin() + from + rows(b));
        part.count();
        part.angle.resize(size_t(part.n) * 3 * Hybrid::PAIRS);
        part.part.assign(1, {q.s, 0, part.n, {}, 0});
        // The state before the first row, and those that these rows make.
        for (size_t i = 0; i < q.state.size(); i++)
            if (q.state[i].at < at + part.n && (i + 1 == q.state.size() || q.state[i + 1].at >= at)) part.part[0].state.push_back(q.state[i]);
        each(b, [&](int, int i) {
            Hybrid::turned(m.at<float>(m.h.cos), m.at<float>(m.h.sin), part.line[size_t(i)].pos, &part.angle[size_t(i) * 3 * Hybrid::PAIRS]);
        });
    }

    // The recurrence of a block, see recurrence.hpp.
    int64_t recur(int b, const Table& in, const Table& out) {
        const Sheet &y = sheet(RAW, b, in), &to = net.sheet(MIXED, b % SLOTS, out.parts * high(b), out.w->rows / out.parts);
        const int from = b * BLOCK, at = all.line[size_t(from)].pos;
        const Recurrence::Results x{y, in.scale.data(), in.bias.data(), &grow[size_t(from)]};
        z.pool.run(all.K, [&](int j, int) { river->head(j, at, rows(b), x, to, high(b)); });
        std::fill_n(&unit[size_t(from)], rows(b), 1.f);
        return start(out, to, sheet(OUT, b, out));
    }

    // What the text before a row says: this is what the processor computes alone.
    int64_t memory(int b, int l, const Table& in, const Table* out) {
        const Sheet& y = sheet(RAW, b, in);
        const HybridLayer& f = m.hybrid[size_t(l)];
        enter(b);
        each(b, [&](int r, int i) { fetch(in, y, i, grow[size_t(r)], part.first(i)); });
        if (f.looks)
            part.remember(l);
        else
            part.recurrence(l);
        if (!out) {
            for (int i = 0; i < part.n; i++)
                if (part.line[size_t(i)].hidden) stay(b * BLOCK + i, i);
            return 0;
        }
        if (f.looks) part.attend(l);
        const int wide = f.looks ? part.A : part.V * Hybrid::UNIT, step = high(b);
        const Sheet& to = net.sheet(MIXED, b % SLOTS, out->parts * step, out->w->rows / out->parts);
        each(b, [&](int r, int i) {
            const float *v = part.second(i), u = unit[size_t(r)] = B::size(v, wide);
            for (int p = 0; p < out->parts; p++) B::half(v + p * to.columns, to.columns, 1 / u, B::row(to, p * step + i));
        });
        return start(*out, to, sheet(OUT, b, *out));
    }

    // A row with a result: the last layer goes on with these alone.
    void stay(int r, int i) {
        const int k = kept++;
        for (int j = 0; j < BRANCHES; j++)
            for (int d = 0; d < D; d += 4) vst1q_f32(all.state(k) + j * D + d, vmulq_n_f32(load(state(r, j) + d), size[size_t(r * BRANCHES + j)]));
        std::copy_n(&after[size_t(r) * BRANCHES], BRANCHES, all.after + k * BRANCHES);
        std::copy_n(part.first(i), all.wa, all.first(k));
        std::copy_n(part.second(i), all.wb, all.second(k));
        std::copy_n(part.turn(i), 3 * Hybrid::PAIRS, &all.angle[size_t(k) * 3 * Hybrid::PAIRS]);
        all.line[size_t(k)] = all.line[size_t(r)];
    }

    int64_t merge(int b, const Table& out, const Table& down) {
        const Sheet& y = sheet(OUT, b, out);
        each(b, [&](int r, int i) {
            float v[B::INNER];
            fetch(out, y, i, unit[size_t(r)], v);
            join(r, v);
        });
        return look(b, down);
    }

    // The experts of every row.
    int64_t route(int b, int l, const Table& router) {
        const Sheet& y = sheet(DOWN, b, router);
        const int E = int(m.h.experts), T = all.slots;
        each(b, [&](int r, int i) {
            float score[1024 + 2 * R];
            fetch(router, y, i, grow[size_t(r)], score);
            int* const e = &pick[size_t(r) * size_t(T)];
            float* const s = &share[size_t(r) * size_t(T)];
            all.choose(score, 1, m.without(l), e, s);
            e[T - 1] = E; // the one that all tokens use
            s[T - 1] = vgetq_lane_f32(sigmoid(vdupq_n_f32(score[E])), 0);
            std::fill_n(results(r), D, 0.f);
        });
        return 0;
    }

    // What the table of n-grams adds before a layer.
    int64_t words(int b, const Table& t) {
        enter(b);
        part.grams(b * BLOCK);
        const int wide = m.hy.grams * m.hy.size;
        const Sheet& to = net.sheet(WORDS, b % SLOTS, high(b), wide);
        each(b, [&](int r, int i) {
            const float *v = part.second(i), u = unit[size_t(r)] = B::size(v, wide);
            B::half(v, wide, 1 / u, B::row(to, i));
        });
        return start(t, to, sheet(RAW, b, t));
    }
    void spell(int b, const HybridLayer& f, const Table& t) {
        const Sheet& y = sheet(RAW, b, t);
        enter(b);
        each(b, [&](int r, int i) {
            fetch(t, y, i, unit[size_t(r)], part.first(i));
            for (int k = 0; k < BRANCHES; k++)
                for (int d = 0; d < D; d += 4) vst1q_f32(part.state(i) + k * D + d, vmulq_n_f32(load(state(r, k) + d), size[size_t(r * BRANCHES + k)]));
        });
        part.spell(f);
        each(b, [&](int r, int i) {
            for (int k = 0; k < BRANCHES; k++) keep(r, k, part.state(i) + k * D);
        });
    }

    // ------------------------------------------------------------------------------------------------ the way through a layer
    // All blocks take all steps. The oldest one that need not wait goes on.
    void chain(const std::vector<Step>& step) {
        struct Way {
            size_t at = 0;
            int64_t job = 0;
        };
        std::vector<Way> way(static_cast<size_t>(blocks));
        std::vector<int> next(step.size(), 0); // which block a serial step takes now
        for (int first = 0; first < blocks;) {
            need(!(cancel && __atomic_load_n(cancel, __ATOMIC_RELAXED)), "cancelled");
            int now = -1;
            int64_t soon = std::numeric_limits<int64_t>::max();
            for (int b = first; b < std::min(blocks, first + SLOTS) && now < 0; b++) {
                const Way& w = way[size_t(b)];
                if (w.at == step.size() || (step[w.at].serial && next[w.at] != b)) continue;
                if (net.ready(w.job))
                    now = b;
                else
                    soon = std::min(soon, w.job);
            }
            if (now < 0) {
                net.finish(soon);
                continue;
            }
            Way& w = way[size_t(now)];
            next[w.at]++;
            w.job = step[w.at].run(now);
            w.at++;
            while (first < blocks && way[size_t(first)].at == step.size()) first++;
        }
        need(net.good(), "the neural engine failed");
    }

    void layer(int l, bool last) {
        HybridLayer& f = m.hybrid[size_t(l)];
        std::vector<Step> step;
        Table t[HybridLayerFile::COUNT];
        const bool grams = f.m[0].t.panels;
        if (grams) t[0] = table(f.m[0], 0);
        t[1] = table(f.m[1], 1, &f.gate[0]);
        const bool recurs = !f.looks && !last;
        const Gate behind{f.ao, f.zo, nullptr, nullptr};
        for (int i = 2; i < (last ? 4 : HybridLayerFile::COUNT); i++) t[i] = table(f.m[i], i, i == 5 ? &f.gate[1] : i == 4 && recurs ? &behind : nullptr);
        if (recurs) {
            if (!river) river = std::make_unique<Recurrence>(all);
            river->start(l);
        }
        if (grams) {
            step.push_back({false, [&](int b) {
                                gather(b, l);
                                return words(b, t[0]);
                            }});
            step.push_back({true, [&](int b) {
                                spell(b, f, t[0]);
                                return look(b, t[1]);
                            }});
        } else
            step.push_back({false, [&](int b) {
                                gather(b, l);
                                return look(b, t[1]);
                            }});
        step.push_back({false, [&](int b) { return decide(b, t[1], t[2]); }});
        step.push_back({false, [&](int b) { return blend(b, f.gate[0], t[2], t[3], sheet(RAW, b, t[3])); }});
        step.push_back({true, [&](int b) { return recurs ? recur(b, t[3], t[4]) : memory(b, l, t[3], last ? nullptr : &t[4]); }});
        if (!last) {
            step.push_back({false, [&](int b) { return merge(b, t[4], t[5]); }});
            step.push_back({false, [&](int b) { return decide(b, t[5], t[6]); }});
            step.push_back({false, [&](int b) { return blend(b, f.gate[1], t[6], t[7], sheet(DOWN, b, t[7]), l); }});
            step.push_back({false, [&](int b) { return route(b, l, t[7]); }});
        }
        chain(step);
    }

    void experts(int l) {
        net.x.assign(input.begin(), input.end());
        net.grow = grow;
        all.x = results(0);
        all.net = &net;
        all.mixture(l, int(m.h.experts) + 1, pick.data(), share.data(), nullptr);
        all.net = nullptr;
        m.store->sure(!all.broken);
    }

    void run() {
        z.work = Map(); // the rows of a pass before
        if (z.lent) m.store->give(std::exchange(z.lent, 0), Store::ROWS);
        Loan loan(m.feed ? m.store.get() : nullptr);
        loan.more(fixed(all) + size_t(n) * line(all));
        struct Quiet { // nothing may use the memory any more when it goes
            Bridge& net;
            ~Quiet() { net.clear(); }
        } quiet{net};
        const size_t N = size_t(n);
        for (int b = 0; b < blocks; b++) {
            home.push_back(&net.sheet(HOME, b, BRANCHES * high(b), D));
            input.push_back(&net.sheet(INPUT, b, high(b), D));
        }
        size.resize(N * BRANCHES);
        after.resize(N * BRANCHES);
        for (auto* v : {&middle, &grow, &unit}) v->resize(N);
        pick.resize(N * size_t(all.slots));
        share.resize(N * size_t(all.slots));
        sums = Map(N * size_t(D) * 4);
        room = Map(size_t(BLOCK) * (all.wa + all.wb) * 4);
        part.a = reinterpret_cast<float*>(room.p);
        part.b = part.a + size_t(BLOCK) * all.wa;
        copy = Map(size_t(BLOCK) * size_t(BRANCHES * D) * 4);
        part.h = reinterpret_cast<float*>(copy.p);
        if (m.feed) m.feed->start(0);
        all.announce();
        const int L = int(m.h.layers);
        for (int l = 0; l < L; l++) {
            need(l != 1 || !m.fault.exchange(false, std::memory_order_relaxed), "interrupted");
            if (l + 1 == L) {
                const int wanted = int(std::count_if(all.line.begin(), all.line.end(), [](const auto& i) { return i.hidden; }));
                all.direct = wanted <= FEW && !(m.flags & ZD_SCALAR);
                all.room(std::max(wanted, 1));
            }
            layer(l, l + 1 == L);
            if (l + 1 < L) experts(l);
        }
        all.line.resize(size_t(kept));
        all.count();
    }
};

void Hybrid::sweep(const int32_t* cancel) {
    Sweep(*this, cancel).run();
    end();
}

int Hybrid::most(int left) {
    static constexpr int LEAST = 2 * Bridge::BLOCK;
    if (left < LEAST || D > Bridge::INNER || D % 16 || int(m.h.experts) > 1024 || !m.bridge() || !m.bridge()->good()) return m.batch;
    if (!m.feed) return left;
    // The conversation needs memory for these tokens, too.
    const size_t have = m.store->spare() + z.lent, base = Sweep::fixed(*this) + size_t(4 << 20), each = Sweep::line(*this) + m.shape->bytes / R + 1;
    const int64_t fit = have > base ? int64_t((have - base) / each) / Bridge::BLOCK * Bridge::BLOCK : 0;
    return fit < LEAST ? m.batch : int(std::min<int64_t>(left, fit));
}
} // namespace
} // namespace zd
