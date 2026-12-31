// A long text through a model whose layers are an attention and a feed-forward network or experts, on the neural engine and the
// processor together, see blocks.hpp. engine.cpp includes this after decoder.hpp.
//
// The processor computes the attention. It unpacks the keys and values of a layer once for all rows, and every thread sees only
// some of them at a time, so they do not leave its cache.
#pragma once
#include "gaze.hpp"

namespace zd {
namespace {
#ifdef __aarch64__
struct Whole : Blocks {
    enum { IN = 120, RAW, MIXED, OUT, INPUT, SCORES, UNITS, SUMS, GATES }; // what a sheet is for. The last one: and those that follow

    static constexpr int MOST = 20480; // hidden units

    // The keys and values of a head for all positions of a layer. half: from 32 dimensions of the values to the next ones.
    struct Past {
        int8_t *key, *val;
        float *ks, *vs; // the scales of the positions
        float* length;  // of 32 positions: the length of the longest key, as whole numbers
    };

    Decoder& all;
    Decoder part; // the rows of a block
    zd_session& s;
    const int D, M, G, E, hd, A, W;
    std::vector<const Sheet*> input;             // of the blocks: what the experts get
    std::vector<float> first, mixed, grow, unit; // [n]: what the inputs of the products were divided by
    std::vector<int> pick;
    std::vector<float> share;
    std::vector<Past> past;
    std::unique_ptr<Gaze> gaze;
    Map state, room, seen; // [n][D], rows of `part`, `past`
    size_t half = 0;
    std::vector<Decoder::Line> left; // rows with a result: the last layer goes on with these alone
    std::vector<float> x, w;         // their state, and their queries

    const Bridge::Text text; // the first one to go: it waits for the engine

    Whole(Decoder& d, const int32_t* stop)
        : Blocks(d.m, d.z, d.n, steps(d)), all(d), part(d.m, d.z), s(*d.line[0].s), D(d.D), M(d.M), G(d.G), E(int(m.h.experts)), hd(d.hd), A(d.A),
          W(d.width),
          text(net, m.feed ? &m.purse : nullptr, B::FULL, [&](int) { return fixed(d) + size_t(blocks * BLOCK) * line(d) + size_t(d.line[0].pos) * unpacked(d); }, stop) {}

    // Blocks on their way at the same time. Those of a large feed-forward network need much memory.
    static int steps(const Decoder& d) { return d.m.h.experts ? 4 : d.M > WIDEST ? 1 : 3; }

    // Bytes for a row, for a token that it sees, and for all that does not depend on their number.
    static size_t line(const Decoder& d) { return size_t(d.D) * (d.m.h.experts ? 6 : 4) + size_t(d.slots) * 8 + unpacked(d) + 64; }
    static size_t unpacked(const Decoder& d) { return size_t(d.G) * size_t(2 * d.hd + 9); }
    static size_t fixed(const Decoder& d) {
        const size_t D = size_t(d.D), M = size_t(d.M), A = size_t(d.A), W = size_t(d.width), E = size_t(d.m.h.experts), high = size_t(steps(d) * BLOCK + SMALL);
        const auto parts = [](size_t k) { return size_t(pieces(int(k))); };
        size_t row = D + parts(D) * W + A + parts(A) * D, table = D * W + A * D;
        if (E)
            row += E, table += D * E;
        else
            row += D + parts(D) * 2 * M + M + parts(M) * D, table += 3 * D * M;
        return (high * row + table) * 2 + size_t(BLOCK) * W * 4 + size_t(d.z.pool.size()) * Gaze::bytes(d.hd, d.group) + (E ? Fleet::bytes(D, M) : 0);
    }

    void prepare() {
        const size_t N = size_t(n), P = size_t(all.line[0].pos + n + R - 1) / R * R;
        for (auto* v : {&first, &mixed, &grow, &unit}) v->resize(N);
        for (int b = 0; E && b < blocks; b++) input.push_back(&net.sheet(INPUT, b, high(b), D));
        pick.resize(E ? N * size_t(all.slots) : 0);
        share.resize(pick.size());
        state = Map(N * size_t(D) * 4);
        all.x = reinterpret_cast<float*>(state.p);
        room = Map(size_t(BLOCK) * size_t(W) * 4);
        part.w = reinterpret_cast<float*>(room.p);
        half = P * R;
        const size_t one = P * size_t(2 * hd + 9);
        seen = Map(one * size_t(G) + 64);
        for (int j = 0; j < G; j++) {
            uint8_t* const p = seen.p + size_t(j) * one;
            int8_t* const key = reinterpret_cast<int8_t*>(p);
            float* const ks = reinterpret_cast<float*>(p + P * size_t(2 * hd));
            past.push_back({key, key + P * size_t(hd), ks, ks + P, ks + 2 * P});
        }
        gaze = std::make_unique<Gaze>(*m.isa, hd, all.group, z.arena.size());
    }

    float* row(int r) const { return all.x + size_t(r) * size_t(D); }

    // ------------------------------------------------------------------------------------------------ the attention
    // The keys and values of 32 positions, as a pass has written them.
    void unpack(int l, int j, int panel) {
        const Slot& c = m.l[size_t(l)].slot[size_t(j)];
        const Past& to = past[size_t(j)];
        alignas(16) uint8_t copy[Slot::scales + 2 * 16 * 256];
        const uint8_t* const o = s.read(l, panel, c.at, c.bytes(), copy);
        const int at = panel * R;
        Decoder::halves(o, 0, to.ks + at);
        Decoder::halves(o, R, to.vs + at);
        int8_t* const key = to.key + size_t(at) * size_t(hd);
        all.keys(c, o + Slot::scales, key);
        int32x4_t sum[R / 4] = {};
        for (int d = 0; d < hd * R; d += 16) {
            const int8x16_t v = vld1q_s8(key + d);
            sum[d / 16 % (R / 4)] = vdotq_s32(sum[d / 16 % (R / 4)], v, v);
        }
        for (int i = 1; i < R / 4; i++) sum[0] = vmaxq_s32(sum[0], sum[i]);
        to.length[panel] = std::sqrt(float(vmaxvq_s32(sum[0])));
        all.values(c, o + Slot::scales + c.keys, to.val + size_t(at) * R, half);
    }
    void history(int l, int from, int to) { // positions
        const int low = from / R, panels = (to + R - 1) / R - low;
        z.pool.run(panels * G, [&](int i, int) { unpack(l, i % G, low + i / G); });
    }

    // Rows r .. e-1 of the block, at most 32, with the heads that share the keys and values j.
    void attention(int l, int r, int e, int j, int id) {
        const Past& q = past[size_t(j)];
        Gaze::Desk& o = gaze->desk[size_t(id)];
        const int k = e - r, group = all.group, window = m.sight(l), end = part.line[size_t(e - 1)].pos + 1;
        const float16_t* const sink = m.l[size_t(l)].sink;
        const auto last = [&](int i) { return part.line[size_t(r + i)].pos + 1; };
        for (int h = 0; h < group; h++) gaze->ask(o, h, k, all.root, [&](int i) { return part.head(r + i, j * group + h); });
        gaze->begin(o, group);
        for (int at = window ? std::max(0, last(0) - window) / R * R : 0; at < end; at += Gaze::SPAN) {
            const int c = std::min(Gaze::SPAN, end - at);
            Sight see;
            see.panels = (c + R - 1) / R;
            for (int i = 0; i < R; i++) {
                see.to[i] = i < k ? std::clamp(last(i) - at, 0, c) : 0;
                see.from[i] = window && i < k ? std::clamp(last(i) - window - at, 0, see.to[i]) : 0;
            }
            gaze->look(o, group, k, {q.key + size_t(at) * size_t(hd), q.val + size_t(at) * R, half, q.ks + at, q.vs + at, q.length + at / R}, c, see, z.arena[size_t(id)].acc);
        }
        for (int h = 0; h < group; h++)
            for (int i = 0; i < k; i++) {
                const float own = sink ? float(sink[j * group + h]) : 0;
                gaze->give(o, h * R + i, sink ? &own : nullptr, part.head(r + i, j * group + h));
            }
    }

    // ------------------------------------------------------------------------------------------------ the steps of a block
    int64_t enter(int b, int l, const Table& t) {
        const Layer& f = m.l[size_t(l)];
        const Sheet& to = net.sheet(IN, b % slots, t.parts * high(b), D / t.parts);
        each(b, [&](int r, int i) {
            float v[8192];
            Range none;
            norm(row(r), f.h1, f.z1, v, 1, D, m.h.eps, &none);
            first[size_t(r)] = send(v, D, to, t.parts, i);
        });
        return start(t, to, sheet(RAW, b, t));
    }

    // out null: the last layer, where only rows with a result go on.
    int64_t look(int b, int l, const Table& in, const Table* out) {
        const Layer& f = m.l[size_t(l)];
        const Sheet& y = sheet(RAW, b, in);
        const int from = b * BLOCK;
        part.line.assign(all.line.begin() + from, all.line.begin() + from + rows(b));
        part.count();
        each(b, [&](int r, int i) { fetch(in, y, i, first[size_t(r)], part.head(i, 0)); });
        const int runs = int(part.run.size()) - 1;
        z.pool.run(runs, [&](int i, int) { part.turn(l, part.run[size_t(i)], part.run[size_t(i + 1)]); });
        if (!out) {
            for (int i = 0; i < part.n; i++)
                if (part.line[size_t(i)].hidden) {
                    left.push_back(part.line[size_t(i)]);
                    x.insert(x.end(), row(from + i), row(from + i) + D);
                    w.insert(w.end(), part.head(i, 0), part.head(i, 0) + W);
                }
            return 0;
        }
        history(l, part.line.front().pos, part.line.back().pos + 1);
        z.pool.run(runs * G, [&](int i, int id) {
            const int k = runs - 1 - i % runs; // the longest ones first
            attention(l, part.run[size_t(k)], part.run[size_t(k + 1)], i / runs, id);
        });
        const Sheet& to = net.sheet(MIXED, b % slots, out->parts * high(b), A / out->parts);
        each(b, [&](int r, int i) {
            float* const v = part.head(i, 0);
            all.leave(f, v);
            mixed[size_t(r)] = send(v, A, to, out->parts, i);
        });
        return start(*out, to, sheet(OUT, b, *out));
    }

    // Adds a result to the rows. own: see CLOSED, or null.
    void add(const Table& t, const Sheet& y, int i, float by, const float16_t* own, float* to) const {
        float v[8192];
        fetch(t, y, i, by, v);
        if (own) return arrive(v, own, to, D, m.muse.least);
        for (int d = 0; d < D; d += 4) vst1q_f32(to + d, vaddq_f32(vld1q_f32(to + d), vld1q_f32(v + d)));
    }

    // The inputs of the second half of a layer.
    void merge(int b, int l, const Table& out, const Sheet& to, int parts) {
        const Layer& f = m.l[size_t(l)];
        const Sheet& y = sheet(OUT, b, out);
        each(b, [&](int r, int i) {
            float v[8192];
            Range none;
            add(out, y, i, mixed[size_t(r)], f.c1, row(r));
            norm(row(r), f.h2, f.z2, v, 1, D, m.h.eps, &none);
            grow[size_t(r)] = send(v, D, to, parts, i);
        });
    }

    // The experts of every row.
    int64_t route(int b, int l, const Table& router) {
        const Sheet& y = sheet(SCORES, b, router);
        const int K = all.slots;
        std::atomic<bool> bad{false};
        each(b, [&](int r, int i) {
            float score[1024 + R], real[1024];
            fetch(router, y, i, grow[size_t(r)], score);
            F most = vdupq_n_f32(0);
            for (int e = 0; e < router.columns; e += 4) most = vmaxq_f32(most, vabsq_f32(vld1q_f32(score + e)));
            if (!(vmaxvq_f32(most) < 1e30f)) {
                bad = true;
                return;
            }
            if (all.sigmoids) all.judge(m.l[size_t(l)], score, real);
            all.choose(score, 1, m.without(l), &pick[size_t(r) * size_t(K)], &share[size_t(r) * size_t(K)], all.sigmoids ? real : nullptr);
        });
        if (bad) net.stop("the neural engine has returned what is not a number");
        return 0;
    }

    // A feed-forward network: the gates and what they multiply, then the hidden units.
    const Sheet& gates(int b, const std::vector<Table>& t, size_t i) { return net.sheet(GATES + int(i), b % slots, t[i].parts * high(b), t[i].columns); }
    int64_t open(int b, const std::vector<Table>& t, const Sheet& in) {
        return net.start([this, b, &t, &in](Neural& e) {
            const char* wrong = nullptr;
            for (size_t i = 0; i < t.size() && !wrong; i++) wrong = e.product(in, *t[i].w, gates(b, t, i), t[i].parts);
            return wrong;
        });
    }
    int64_t units(int b, int l, const std::vector<Table>& t, const Table& down) {
        const Layer& f = m.l[size_t(l)];
        const Sheet& to = net.sheet(UNITS, b % slots, down.parts * high(b), M / down.parts);
        std::vector<const Sheet*> y;
        for (size_t i = 0; i < t.size(); i++) y.push_back(&gates(b, t, i));
        each(b, [&](int r, int i) {
            float v[WIDEST], h[MOST];
            Decoder::Extent none{vdupq_n_f32(0), vdupq_n_f32(0)};
            for (size_t c = 0; c < t.size(); c++) {
                fetch(t[c], *y[c], i, grow[size_t(r)], v);
                for (int d = 0; d < t[c].columns; d += R) {
                    const int at = (int(c) * WIDEST + d) / 2;
                    all.gate(v + d, f.zd ? f.zd + at : nullptr, nullptr, h + at, none);
                }
            }
            unit[size_t(r)] = send(h, M, to, down.parts, i);
        });
        return start(down, to, sheet(SUMS, b, down));
    }

    // ------------------------------------------------------------------------------------------------ the way through a layer
    void layer(int l, bool last) {
        Layer& f = m.l[size_t(l)];
        m.enter(l);
        const int far = m.sight(l), before = all.line[0].pos;
        if (!last && before) history(l, far ? std::max(0, before - far) : 0, before);
        std::vector<Step> step;
        std::vector<Table> t, up;
        t.push_back(table(f.m[0], 0, pieces(D)));
        if (!last) {
            t.push_back(table(f.m[1], 1, pieces(A), nullptr, f.so));
            if (E)
                t.push_back(table(f.m[2], 2, 1));
            else {
                up = tables(f.m[2], 2, pieces(D), nullptr, f.g);
                t.push_back(table(f.m[3], 3, pieces(M), nullptr, f.d));
            }
        }
        step.push_back({false, [&](int b) { return enter(b, l, t[0]); }});
        step.push_back({true, [&](int b) { return look(b, l, t[0], last ? nullptr : &t[1]); }});
        if (!last && E) {
            step.push_back({false, [&](int b) {
                                merge(b, l, t[1], *input[size_t(b)], 1);
                                return start(t[2], *input[size_t(b)], sheet(SCORES, b, t[2]));
                            }});
            step.push_back({false, [&](int b) { return route(b, l, t[2]); }});
        } else if (!last) {
            const auto in = [&](int b) -> const Sheet& { return net.sheet(INPUT, b % slots, up[0].parts * high(b), D / up[0].parts); };
            step.push_back({false, [&, in](int b) {
                                merge(b, l, t[1], in(b), up[0].parts);
                                return open(b, up, in(b));
                            }});
            step.push_back({false, [&](int b) { return units(b, l, up, t[2]); }});
            step.push_back({false, [&](int b) {
                                const Sheet& y = sheet(SUMS, b, t[2]);
                                each(b, [&](int r, int i) { add(t[2], y, i, unit[size_t(r)], f.c2, row(r)); });
                                return 0;
                            }});
        }
        net.chain(blocks, slots, step);
    }

    void experts(int l) {
        net.x = input;
        net.grow = grow;
        all.net = &net;
        all.mixture(l, E + m.shared, pick.data(), share.data(), nullptr);
        all.net = nullptr;
        m.store->sure(!all.broken);
    }

    void run() {
        z.work = Map(); // the rows of a pass before
        if (z.lent) m.store->give(std::exchange(z.lent, 0), Store::ROWS);
        net.forget(INPUT, std::max(blocks, slots)); // of a longer text
        prepare();
        if (m.feed) m.feed->start(0);
        tokens(all, [&](int r, const float* v) { std::copy_n(v, D, row(r)); });
        const int L = int(m.h.layers);
        for (int l = 0; l < L; l++) {
            need(l != 1 || !m.fault.exchange(false, std::memory_order_relaxed), "interrupted");
            layer(l, l + 1 == L);
            if (E && l + 1 < L) experts(l);
            if (l + 1 < L) all.note(l);
            if (s.seen) s.seen->store(all.line[0].pos + int(int64_t(n) * (l + 1) / (L + 1)), std::memory_order_relaxed);
        }
        m.helped += n;
        // The last layer, for the rows with a result.
        all.line = left;
        all.count();
        all.loose = false;
        all.faint = 0;
        if (all.n) {
            all.space(all.n);
            std::copy(x.begin(), x.end(), all.x);
            std::copy(w.begin(), w.end(), all.w);
        }
        all.onward(L - 1, nullptr);
        if (all.n) all.end();
    }
};

void Decoder::sweep(Spill* spill, const int32_t* cancel) {
    if (spill) throw Bridge::Failure("a part of the conversation is not in memory");
    Whole(*this, cancel).run();
}

int Decoder::most(zd_session& s, int from, int left) {
    static constexpr int LEAST = Bridge::BLOCK;
    if (unaided || m.h.kind != 2 || left < LEAST || D > 8192 || D % 64 || M > Whole::MOST || M % 64 || A % 64 || m.h.experts > 1024 || m.card || m.aide ||
        m.flags & ZD_SCALAR || !m.bridge() || !m.bridge()->good())
        return 0;
    if (!m.feed) return left;
    // The conversation needs memory for these tokens, too. If it cannot have that for all of them, the rest goes another way, see Spill.
    const size_t kept = m.bridge()->kept(), have = kept + m.purse.spare() + s.lent, talk = s.file < 0 ? 0 : m.segment / R + 1, each = Whole::line(*this),
                 base = Whole::fixed(*this) + size_t(4 << 20) + size_t(from) * (Whole::unpacked(*this) + talk);
    const int rows = Bridge::part(have, base, each, talk, left, LEAST);
    return rows ? rows : Bridge::part(have, base, each + talk, 0, left, LEAST);
}
#else
void Decoder::sweep(Spill*, const int32_t*) {}
int Decoder::most(zd_session&, int, int) { return 0; }
#endif
} // namespace
} // namespace zd
