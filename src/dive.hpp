// A long text through DeepSeek V4 on the neural engine and the processor together, see blocks.hpp. engine.cpp includes this after
// deep.hpp.
//
// A layer has 257 experts with 25 million weights each, and the disk needs nearly a second for them. A pass with 256 rows needs
// most of them. Here they come once for all rows. The processor mixes the branches and computes the attention: every row sees the
// last 128 tokens and older vectors, all of them or the best ones, and all of its heads see the same.
#pragma once
#include "gaze.hpp"

namespace zd {
namespace {
#ifdef __aarch64__
struct Dive : Blocks {
    static constexpr int BRANCHES = Deep::BRANCHES, GROUPS = DeepLayerFile::PARTS, SLOTS = 3, WIDE = Deep::WIDE, INDEX = Deep::INDEX, PAIRS = Deep::PAIRS;
    enum { IN = 150, RAW, QUERY, MID, OUT, INPUT, ROUTE, SCORES, HEADS = 160, GIVEN = 170, RANKS = 180 }; // what a sheet is for. The last three: and those that follow

    // Vectors of a layer, as the queries want them.
    struct Vectors {
        int8_t *key, *val; // in panels of 32, see Gaze
        size_t half;
        std::vector<const int8_t*> at; // where the conversation has them
        std::vector<float> scale, length; // [vectors], [panels]
    };

    // What a thread needs besides Gaze::Desk.
    struct Desk {
        float* row;                 // [A]: the queries of a row, then what they get
        int8_t *key, *val;          // the older vectors that a row has chosen
        float *scale, *length;
        uint8_t* query;             // for the choice: [H][2][INDEX/4][16 rows][2 digits][4]
        float *ask, *alpha;         // [32 rows][some heads][INDEX], [H][32 rows]
        int32_t* score;             // [panels][32 rows][32]
        int* best;                  // [32 rows][choice]
    };

    Deep& all;
    Deep part; // the rows of a block, for what the processor computes alone
    const int D, Q, K, H, A, origin, choice; // origin: tokens that the conversation had. choice: a row sees so many older vectors
    std::vector<const Sheet*> input;                   // of the blocks: what the experts get
    std::vector<float> sizes, after;                   // [n][4]: of the branches, and what each gets of a result
    std::vector<float> enters, query, given, mid, grow; // [n], given: [n][GROUPS]. What the inputs of the products were divided by
    std::vector<int> taken;
    std::vector<float> share;
    Map states, sums, room, vectors, desks; // [n][4][D] in half precision. [n][D]: what the experts return. Rows of `part`, vectors, `desk`
    int kept = 0;                        // rows with a result
    std::unique_ptr<Gaze> gaze;
    std::vector<Desk> desk;
    Vectors near, far, index; // of the last tokens, older ones, and the index for their choice
    int base = 0;             // the position of the first one in `near`

    const Bridge::Text text; // the first one to go: it waits for the engine

    Dive(Deep& d, const int32_t* stop)
        : Blocks(d.m, d.z, d.n, SLOTS), all(d), part(d.m, d.z), D(d.D), Q(d.Q), K(d.K), H(d.H), A(d.A),
          origin(d.line[0].pos), choice(m.d.choice),
          text(net, m.feed ? &m.purse : nullptr, fixed(d) + size_t(blocks * BLOCK) * line(d) + size_t(origin) * past(d), stop) {}

    // Bytes for a row, for a token before the text, and for all that does not depend on their number.
    static size_t line(const Deep& d) { return size_t(d.D) * (2 * BRANCHES + 4 + 2) + size_t(d.slots) * 8 + (GROUPS + 4 + 2 * BRANCHES) * 4 + 2 * WIDE + 16 + past(d); }
    static size_t past(const Deep& d) { return INDEX / 4 + 2 * WIDE / 128 + 16 + d.z.arena.size() * R; }
    static size_t fixed(const Deep& d) {
        std::map<std::array<int, 3>, size_t> sheet; // of a block, and tables: the layers do not all have the same sizes
        const size_t high = SLOTS * BLOCK + SMALL;
        for (const DeepLayer& l : d.m.deep)
            for (int i = 0; i < DeepLayerFile::COUNT; i++) {
                const int k = l.m[i].t.k, columns = l.m[i].t.panels * R;
                if (!columns) continue;
                sheet[{0, i, k * 65536 + columns}] = size_t(k) * size_t(columns);
                sheet[{1, i, k}] = high * size_t(k);
                sheet[{2, i, columns}] = high * size_t(pieces(k)) * size_t(columns);
            }
        size_t all = 0;
        for (const auto& i : sheet) all += i.second;
        return all * 2 + d.z.arena.size() * size_t(BRANCHES * d.D) * 4 + size_t(BLOCK) * d.wa * 4 + Fleet::bytes(size_t(d.D), size_t(d.M)) +
               size_t(2 * WIDE) * size_t(d.m.d.choice + 6 * R) + d.z.arena.size() * (Gaze::bytes(WIDE, groups(d.H)) + desktop(d, 0));
    }
    // Groups of 32 heads.
    static int groups(int heads) { return (heads + R - 1) / R; }
    static constexpr int SOME4 = 8; // heads whose queries for the choice are fetched at once
    // Bytes of a Desk for a conversation of so many tokens.
    static size_t desktop(const Deep& d, int tokens) {
        const size_t H = size_t(d.H), most = size_t(d.m.d.choice + 2 * R);
        return size_t(d.A) * 4 + most * (2 * WIDE + 8) + H * size_t(2 * R * INDEX) + std::max(size_t(R * SOME4 * INDEX), size_t(tokens / 4 + R)) * 4 + H * R * 4 + size_t(tokens / 4 + R) * R * 4 + most * R * 4 + 16 * 64;
    }

    float16_t* state(int r) const { return reinterpret_cast<float16_t*>(states.p) + size_t(r) * size_t(BRANCHES * D); }
    float* results(int r) const { return reinterpret_cast<float*>(sums.p) + size_t(r) * size_t(D); }

    // ------------------------------------------------------------------------------------------------ steps
    // Adds a result to the branches of a row and mixes them. They stay divided by their size, so half precision is enough. y:
    // the input of the next half of the layer. result null: y is the vector of the token.
    void mix(int r, int id, const DeepLayer& f, int half, const float* result, float* y) {
        float* const own = part.state(id);
        const float16_t* const v = state(r);
        for (int k = 0; k < BRANCHES; k++) {
            float* const o = own + k * D;
            if (!result) {
                std::memcpy(o, y, size_t(D) * 4);
                continue;
            }
            const F by = vdupq_n_f32(sizes[size_t(r * BRANCHES + k)]), some = vdupq_n_f32(after[size_t(r * BRANCHES + k)]);
            for (int d = 0; d < D; d += 4) vst1q_f32(o + d, vfmaq_f32(vmulq_f32(load(v + k * D + d), by), vld1q_f32(result + d), some));
        }
        part.mix(id, f, half, y);
        std::copy_n(part.after + BRANCHES * id, BRANCHES, &after[size_t(r) * BRANCHES]);
        for (int k = 0; k < BRANCHES; k++) {
            const float* const o = own + k * D;
            const float by = sizes[size_t(r * BRANCHES + k)] = B::size(o, D);
            B::half(o, D, 1 / by, state(r) + k * D);
        }
    }

    // Rows of the text as a pass of their own.
    void enter(int from, int count) {
        part.line.assign(all.line.begin() + from, all.line.begin() + from + count);
        part.count();
        for (int i = 0; i < count; i++)
            for (int k = 0; k < 2; k++) part.turned(part.line[size_t(i)].pos, k, &part.angle[size_t(2 * i + k) * 3 * Deep::PAIRS]);
    }

    int64_t begin(int b, int l, const Table& t) {
        const DeepLayer& f = m.deep[size_t(l)];
        const Sheet& to = net.sheet(IN, b % slots, t.parts * high(b), D / t.parts);
        each(b, [&](int r, int i, int id) {
            float y[8192];
            Range none;
            if (!l) {
                try {
                    all.token(all.line[size_t(r)].token, y);
                } catch (...) {
                    all.broken = true;
                    return;
                }
            }
            mix(r, id, f, 0, l ? results(r) : nullptr, y);
            norm(y, f.n1, f.z1, y, 1, D, m.h.eps, &none);
            enters[size_t(r)] = send(y, D, to, t.parts, i);
        });
        need(!all.broken, "the weight file is damaged or cannot be read");
        return start(t, to, sheet(RAW, b, t));
    }

    // What the conversation remembers. Then the queries. out null: the last layer, where only rows with a result go on.
    int64_t remember(int b, int l, const Table& in, const std::vector<Table>* out) {
        const DeepLayer& f = m.deep[size_t(l)];
        const Sheet& y = sheet(RAW, b, in);
        enter(b * BLOCK, rows(b));
        Deep::Part& p = part.part[0];
        const int start = part.line.front().pos, end = part.line.back().pos + 1;
        p.count = part.n;
        p.due.clear();
        for (const Past::Mark& i : all.part[0].due)
            if (i.at > start && i.at <= end) p.due.push_back(i);
        each(b, [&](int r, int i) {
            float* const a = part.a + size_t(i) * part.wa;
            fetch(in, y, i, enters[size_t(r)], a);
            const Deep::Line& q = part.line[size_t(i)];
            part.vector(a + Q, f.kn, part.turn(i, f.ratio), Deep::past(q.s).tokens(l, q.pos / R), q.pos % R);
        });
        part.older(l);
        collect(l, start, end);
        if (!out) {
            for (int i = 0; i < part.n; i++)
                if (part.line[size_t(i)].hidden) stay(b * BLOCK + i, i);
            return 0;
        }
        const Sheet& to = net.sheet(QUERY, b % slots, high(b), Q);
        each(b, [&](int r, int i) {
            float v[B::INNER];
            Range none;
            norm(part.a + size_t(i) * part.wa, f.qn, f.zq, v, 1, Q, m.h.eps, &none);
            query[size_t(r)] = send(v, Q, to, 1, i);
        });
        std::vector<const Sheet*> o;
        for (size_t j = 0; j < out->size(); j++) o.push_back(&sheet(HEADS + int(j), b, (*out)[j]));
        return net.start([out, o, &to](Neural& e) {
            const char* wrong = nullptr;
            for (size_t j = 0; j < o.size() && !wrong; j++) wrong = e.product(to, *(*out)[j].w, *o[j], 1);
            return wrong;
        });
    }

    // The vectors of the tokens from .. to-1, and the older ones that end there, as the queries want them.
    void collect(int l, int from, int to) {
        const DeepLayer& f = m.deep[size_t(l)];
        const Past& past = Deep::past(all.line[0].s);
        const auto take = [&](Vectors& v, int first, int last, int most, int size, auto&& where) {
            z.pool.run((last + R - 1) / R - first / R, [&](int i, int) {
                const int p = first / R + i;
                float length = 0;
                for (int g = p * R; g < std::min(last, (p + 1) * R); g++) {
                    if (g >= first) {
                        const auto [x, row] = where(g);
                        v.at[size_t(g)] = x.row(row);
                        v.scale[size_t(g)] = x.scale[row];
                    }
                    length = std::max(length, Gaze::length(v.at[size_t(g)], size));
                }
                v.length[size_t(p)] = length;
                if (p * R < most) Gaze::turn(&v.at[size_t(p * R)], std::min(R, last - p * R), size, v.key + size_t(p * R) * size_t(size), v.val ? v.val + size_t(p * R) * R : nullptr, v.half);
            });
        };
        take(near, from - base, to - base, 1 << 30, WIDE, [&](int g) { return std::pair(past.tokens(l, (base + g) / R), (base + g) % R); });
        if (!f.ratio) return;
        const int first = from / f.ratio, last = to / f.ratio, each = PastShape::older(f.ratio);
        const auto block = [&](int g) { return ((g + 1) * f.ratio - 1) / R; };
        take(far, first, last, f.ratio == 4 ? choice : 1 << 30, WIDE, [&](int g) { return std::pair(past.older(l, block(g)), g % each); });
        if (f.ratio == 4) take(index, first, last, 1 << 30, INDEX, [&](int g) { return std::pair(past.index(l, block(g)), g % each); });
    }

    // A row with a result: the last layer goes on with these alone.
    void stay(int r, int i) {
        const int k = kept++;
        for (int j = 0; j < BRANCHES; j++)
            for (int d = 0; d < D; d += 4) vst1q_f32(all.state(k) + j * D + d, vmulq_n_f32(load(state(r) + j * D + d), sizes[size_t(r * BRANCHES + j)]));
        std::copy_n(&after[size_t(r) * BRANCHES], BRANCHES, all.after + k * BRANCHES);
        std::copy_n(part.a + size_t(i) * part.wa, all.wa, all.a + size_t(k) * all.wa);
        std::copy_n(part.turn(i, false), 6 * Deep::PAIRS, &all.angle[size_t(k) * 6 * Deep::PAIRS]);
        all.line[size_t(k)] = all.line[size_t(r)];
    }

    // Columns of a matrix that is in several tables.
    static void gather(const std::vector<Table>& t, const std::vector<const Sheet*>& y, int i, float by, float* o, int from, int to) {
        for (size_t j = 0; from < to; to -= t[j].columns, from = std::max(0, from - t[j].columns), j++)
            if (from < t[j].columns) {
                const int end = std::min(to, t[j].columns);
                fetch(t[j], *y[j], i, by, o - from, from, end);
                o += end - from;
            }
    }

    // The attention of a block, and its results in groups of heads.
    int64_t attend(int b, int l, const Table& in, const std::vector<Table>& heads, const std::vector<Table>& to) {
        std::vector<const Sheet*> h, o, u;
        for (size_t j = 0; j < heads.size(); j++) h.push_back(&sheet(HEADS + int(j), b, heads[j]));
        for (int g = 0; g < GROUPS; g++) {
            o.push_back(&net.sheet(GIVEN + g, b % slots, to[size_t(g)].parts * high(b), K / to[size_t(g)].parts));
            u.push_back(&sheet(RANKS + g, b, to[size_t(g)]));
        }
        const DeepLayer& f = m.deep[size_t(l)];
        const Sheet& y = sheet(RAW, b, in);
        z.pool.run((rows(b) + R - 1) / R, [&](int i, int id) {
            const int first = i * R, c = std::min(R, rows(b) - first);
            if (f.ratio == 4 && Deep::count_older(f, origin + b * BLOCK + first + c - 1) > choice) choose(f, b, first, c, id, in, y, heads, h);
            for (int r = first; r < first + c; r++) look(f, b, r, r - first, id, heads, h, to, o);
        });
        return net.start([o, u, &to](Neural& e) {
            const char* wrong = nullptr;
            for (size_t g = 0; g < o.size() && !wrong; g++) wrong = e.product(*o[g], *to[g].w, *u[g], to[g].parts);
            return wrong;
        });
    }

    // One row. j: of those whose choice was made together.
    void look(const DeepLayer& f, int b, int i, int j, int id, const std::vector<Table>& heads, const std::vector<const Sheet*>& h, const std::vector<Table>& to,
              const std::vector<const Sheet*>& o) {
        const Desk& d = desk[size_t(id)];
        Gaze::Desk& g = gaze->desk[size_t(id)];
        int32_t* const acc = z.arena[size_t(id)].acc;
        const size_t r = size_t(b * BLOCK + i);
        const int pos = origin + int(r), groups = Dive::groups(H), k = std::min(H, R);
        float t[3 * PAIRS];
        all.turned(pos, f.ratio, t);
        gather(heads, h, i, query[r], d.row, 0, A);
        for (int e = 0; e < H; e++) {
            float* const q = d.row + e * WIDE;
            F s[4];
            for (F& x : s) x = vdupq_n_f32(0);
            for (int c = 0; c < WIDE; c += 16)
                for (int n4 = 0; n4 < 4; n4++) s[n4] = vfmaq_f32(s[n4], vld1q_f32(q + c + 4 * n4), vld1q_f32(q + c + 4 * n4));
            Gaze::scaled(q, 1 / std::sqrt(vaddvq_f32(merged(s, false)) / float(WIDE) + m.h.eps), WIDE);
            rope(q + Deep::FREE, q + Deep::FREE, t, t + PAIRS, 16, 2 * PAIRS);
        }
        for (int e = 0; e < groups; e++) gaze->ask(g, e, k, all.root, [&](int n4) { return d.row + (e * R + n4) * WIDE; });
        gaze->begin(g, groups);
        const auto see = [&](const Gaze::Keys& v, int from, int count) {
            Sight s;
            s.panels = (count + R - 1) / R;
            for (int e = 0; e < R; e++) s.from[e] = e < k ? from : 0, s.to[e] = e < k ? count : 0;
            gaze->look(g, groups, k, v, count, s, acc);
        };
        const auto some = [](const Vectors& v, int at) {
            return Gaze::Keys{v.key + size_t(at) * WIDE, v.val + size_t(at) * R, v.half, &v.scale[size_t(at)], &v.scale[size_t(at)], &v.length[size_t(at / R)]};
        };
        const int low = std::max(0, pos + 1 - Past::WINDOW) - base, at = low / R * R;
        see(some(near, at), low - at, pos + 1 - base - at);
        const int old = Deep::count_older(f, pos);
        if (f.ratio == 4 && old > choice) {
            const int* const best = d.best + j * choice;
            for (int p = 0; p * R < choice; p++) {
                const int8_t* x[R];
                const int c = std::min(R, choice - p * R);
                float length = 0;
                for (int e = 0; e < c; e++) {
                    const size_t v = size_t(best[p * R + e]);
                    x[e] = far.at[v];
                    d.scale[p * R + e] = far.scale[v];
                    length = std::max(length, far.length[v / R]);
                }
                d.length[p] = length;
                Gaze::turn(x, c, WIDE, d.key + p * R * WIDE, d.val + p * R * R, size_t((choice + R - 1) / R * R * R));
            }
            for (int a = 0; a < choice; a += Gaze::SPAN)
                see({d.key + a * WIDE, d.val + a * R, size_t((choice + R - 1) / R * R * R), d.scale + a, d.scale + a, d.length + a / R}, 0, std::min(Gaze::SPAN, choice - a));
        } else
            for (int a = 0; a < old; a += Gaze::SPAN) see(some(far, a), 0, std::min(Gaze::SPAN, old - a));
        for (int e = 0; e < H; e++) {
            float* const q = d.row + e * WIDE;
            gaze->give(g, e, &f.sink[e], q);
            rope(q + Deep::FREE, q + Deep::FREE, t, t + 2 * PAIRS, 16, 2 * PAIRS);
        }
        for (int p = 0; p < GROUPS; p++) {
            float* const v = d.row + p * K;
            for (int c = 0; c < K; c += 4) vst1q_f32(v + c, vsubq_f32(vmulq_f32(vld1q_f32(v + c), load(f.ao + p * K + c)), load(f.zo + p * K + c)));
            given[r * GROUPS + size_t(p)] = send(v, K, *o[size_t(p)], to[size_t(p)].parts, i);
        }
    }

    // The best older vectors for up to 32 rows of a block. All heads vote for them: only products above zero count.
    void choose(const DeepLayer& f, int b, int first, int c, int id, const Table& in, const Sheet& y, const std::vector<Table>& heads, const std::vector<const Sheet*>& h) {
        const Desk& d = desk[size_t(id)];
        int16_t* const out = gaze->desk[size_t(id)].score;
        const int pos = origin + b * BLOCK + first, count = Deep::count_older(f, pos + c - 1), panels = (count + R - 1) / R, head = all.columns(4).head;
        const float longest = *std::max_element(index.length.begin(), index.length.begin() + panels);
        std::vector<float> most(R, 1e-30f);
        std::vector<int> less(static_cast<size_t>(H));
        float weigh[R][1024 / 4], t[R][3 * PAIRS];
        for (int r = 0; r < c; r++) {
            fetch(in, y, first + r, enters[size_t(b * BLOCK + first + r)], weigh[r] - head, head, head + H);
            all.turned(pos + r, true, t[r]);
        }
        for (int e = 0; e < H; e++) {
            const int some = e % SOME4;
            for (int r = 0; r < c && !some; r++) gather(heads, h, first + r, query[size_t(b * BLOCK + first + r)], d.ask + r * SOME4 * INDEX, A + e * INDEX, A + std::min(H, e + SOME4) * INDEX);
            const auto vector = [&](int r) {
                float* const q = d.ask + (r * SOME4 + some) * INDEX;
                rope(q + INDEX - 2 * PAIRS, q + INDEX - 2 * PAIRS, t[r], t[r] + PAIRS, 16, 2 * PAIRS);
                return q;
            };
            const float length = gaze->pack(c, INDEX, gaze->desk[size_t(id)].digit, d.query + size_t(e * 2 * R * INDEX), d.alpha + e * R, 1, vector);
            less[size_t(e)] = Gaze::spare(longest * length);
            for (int r = 0; r < c; r++) {
                float& w = d.alpha[e * R + r];
                w *= weigh[r][e] * float(1 << less[size_t(e)]);
                most[size_t(r)] = std::max(most[size_t(r)], std::abs(w));
            }
        }
        // Products of up to 14 bits, weights of 11, up to 64 heads: the sums fit into 32 bits.
        const float unit = float((1 << 17) / std::max(64, H));
        std::memset(d.score, 0, size_t(panels) * R * R * 4);
        for (int at = 0; at < panels; at += Gaze::SPAN / R) {
            const int here = std::min(Gaze::SPAN / R, panels - at);
            for (int e = 0; e < H; e++) {
                int16_t w[R] = {};
                for (int r = 0; r < c; r++) w[r] = int16_t(std::lrint(d.alpha[e * R + r] / most[size_t(r)] * unit));
                gaze->match(d.query + size_t(e * 2 * R * INDEX), INDEX, index.key + size_t(at * R) * INDEX, here, less[size_t(e)], out);
                for (int p = 0; p < here; p++)
                    for (int r = 0; r < c; r++) {
                        const int16_t* const v = out + (p * R + r) * R;
                        int32_t* const s = d.score + ((at + p) * R + r) * R;
                        for (int g = 0; g < R; g += 8) {
                            const int16x8_t x = vmaxq_s16(vld1q_s16(v + g), vdupq_n_s16(0));
                            vst1q_s32(s + g, vmlal_n_s16(vld1q_s32(s + g), vget_low_s16(x), w[r]));
                            vst1q_s32(s + g + 4, vmlal_high_n_s16(vld1q_s32(s + g + 4), x, w[r]));
                        }
                    }
            }
        }
        for (int r = 0; r < c; r++)
            if (const int old = Deep::count_older(f, pos + r); old > choice) {
                float* const s = d.ask; // nobody needs it any more
                for (int g = 0; g < old; g += 4) vst1q_f32(s + g, vmulq_f32(vcvtq_f32_s32(vld1q_s32(d.score + (g / R * R + r) * R + g % R)), vld1q_f32(&index.scale[size_t(g)])));
                largest(s, old, choice, d.best + r * choice);
            }
    }

    // The `few` largest ones of n numbers, in their order. Equal ones: the first.
    static void largest(const float* s, int n, int few, int* o) {
        static constexpr int PARTS4 = 1024;
        float low = s[0], high = s[0];
        for (int i = 0; i < n; i++) low = std::min(low, s[i]), high = std::max(high, s[i]);
        const float by = high > low ? float(PARTS4 - 1) / (high - low) : 0;
        const auto part = [&](float v) { return std::clamp(int((v - low) * by), 0, PARTS4 - 1); };
        int count[PARTS4] = {}, last = PARTS4 - 1, more = few;
        for (int i = 0; i < n; i++) count[part(s[i])]++;
        while (count[last] < more) more -= count[last--];
        // All above the last part, and `more` of that one.
        std::vector<int> edge;
        for (int i = 0; i < n; i++)
            if (part(s[i]) == last) edge.push_back(i);
        std::nth_element(edge.begin(), edge.begin() + more - 1, edge.end(), [&](int u, int v) { return s[u] != s[v] ? s[u] > s[v] : u < v; });
        std::sort(edge.begin(), edge.begin() + more);
        for (int i = 0, k = 0; i < n; i++) {
            const int p = part(s[i]);
            if (p > last || (p == last && k < more && edge[size_t(k)] == i && ++k)) *o++ = i;
        }
    }

    int64_t collect(int b, const std::vector<Table>& ranks, const Table& out) {
        const int wide = GROUPS * all.rank;
        const Sheet& to = net.sheet(MID, b % slots, out.parts * high(b), wide / out.parts);
        std::vector<const Sheet*> y;
        for (int g = 0; g < GROUPS; g++) y.push_back(&sheet(RANKS + g, b, ranks[size_t(g)]));
        each(b, [&](int r, int i) {
            float v[16384];
            for (int g = 0; g < GROUPS; g++) fetch(ranks[size_t(g)], *y[size_t(g)], i, given[size_t(r * GROUPS + g)], v + g * all.rank);
            mid[size_t(r)] = send(v, wide, to, out.parts, i);
        });
        return start(out, to, sheet(OUT, b, out));
    }

    // The inputs of the experts and of the router, which has them in parts.
    int64_t merge(int b, int l, const Table& out, const Table& router) {
        const DeepLayer& f = m.deep[size_t(l)];
        const Sheet &y = sheet(OUT, b, out), &to = net.sheet(ROUTE, b % slots, router.parts * high(b), D / router.parts);
        each(b, [&](int r, int i, int id) {
            float v[8192], x[8192];
            Range none;
            fetch(out, y, i, mid[size_t(r)], v);
            mix(r, id, f, 1, v, x);
            norm(x, f.n2, f.z2, v, 1, D, m.h.eps, &none);
            const float by = grow[size_t(r)] = send(v, D, to, router.parts, i);
            B::half(v, D, 1 / by, B::row(*input[size_t(b)], i));
        });
        return start(router, to, sheet(SCORES, b, router));
    }

    // The experts of every row.
    int64_t route(int b, int l, const Table& router) {
        const DeepLayer& f = m.deep[size_t(l)];
        const Sheet& y = sheet(SCORES, b, router);
        const size_t T = size_t(all.slots);
        std::atomic<bool> bad{false};
        each(b, [&](int r, int i) {
            float score[1024 + R];
            fetch(router, y, i, grow[size_t(r)], score);
            F most = vdupq_n_f32(0);
            for (int e = 0; e < router.columns; e += 4) most = vmaxq_f32(most, vabsq_f32(vld1q_f32(score + e)));
            if (!(vmaxvq_f32(most) < 1e30f)) {
                bad = true;
                return;
            }
            all.choose(f, m.without(l), all.line[size_t(r)].token, score, &taken[size_t(r) * T], &share[size_t(r) * T], nullptr);
            std::fill_n(results(r), D, 0.f);
        });
        if (bad) net.stop("the neural engine has returned what is not a number");
        return 0;
    }

    // ------------------------------------------------------------------------------------------------ the way through a layer
    void layer(int l, bool last) {
        DeepLayer& f = m.deep[size_t(l)];
        std::vector<Table> t, heads, ranks; // those with one matrix: the first, the one behind the groups, the router
        t.push_back(table(f.m[0], 0, pieces(D)));
        if (!last && origin) collect(l, 0, origin);
        std::vector<Step> step;
        step.push_back({false, [&](int b) { return begin(b, l, t[0]); }});
        step.push_back({true, [&](int b) { return remember(b, l, t[0], last ? nullptr : &heads); }});
        if (!last) {
            heads = tables(f.m[1], 1, 1);
            for (int g = 0; g < GROUPS; g++) ranks.push_back(table(f.m[2 + g], 2 + g, pieces(K)));
            t.push_back(table(f.m[2 + GROUPS], 2 + GROUPS, pieces(GROUPS * all.rank)));
            t.push_back(table(f.m[3 + GROUPS], 3 + GROUPS, pieces(D)));
            step.push_back({false, [&](int b) { return attend(b, l, t[0], heads, ranks); }});
            step.push_back({false, [&](int b) { return collect(b, ranks, t[1]); }});
            step.push_back({false, [&](int b) { return merge(b, l, t[1], t[2]); }});
            step.push_back({false, [&](int b) { return route(b, l, t[2]); }});
        }
        net.chain(blocks, slots, step);
    }

    void experts(int l) {
        net.x = input;
        net.grow = grow;
        all.x = results(0);
        all.net = &net;
        all.mixture(l, int(m.h.experts) + 1, taken.data(), share.data(), nullptr);
        all.net = nullptr;
        m.store->sure(!all.broken);
    }

    // Memory for the attention.
    void prepare() {
        base = std::max(0, origin - Past::WINDOW) / R * R;
        int most = 0;
        bool four = false;
        for (const DeepLayer& f : m.deep) {
            if (f.ratio) most = std::max(most, f.ratio == 4 ? std::min(choice, (origin + n) / 4) : (origin + n) / f.ratio);
            four |= f.ratio == 4;
        }
        const auto whole = [](int c) { return size_t((c + R - 1) / R * R); };
        const size_t P = whole(origin + n - base), O = whole(most), I = four ? whole((origin + n) / 4) : 0, T = z.arena.size(), each = desktop(all, origin + n);
        vectors = Map((P + O) * size_t(2 * WIDE) + I * INDEX + 64);
        int8_t* p = reinterpret_cast<int8_t*>(vectors.p);
        const auto take = [&](size_t bytes) { return std::exchange(p, p + bytes); };
        near = {take(P * WIDE), take(P * WIDE), P * R, {}, {}, {}};
        far = {take(O * WIDE), take(O * WIDE), O * R, {}, {}, {}};
        index = {take(I * INDEX), nullptr, 0, {}, {}, {}};
        for (auto& [v, count] : {std::pair(&near, P), std::pair(&far, std::max(O, I)), std::pair(&index, I)}) {
            v->at.resize(count);
            v->scale.assign(count + 4, 0);
            v->length.resize(count / R);
        }
        gaze = std::make_unique<Gaze>(*m.isa, WIDE, groups(H), T);
        desks = Map(each * T);
        const size_t C = whole(choice);
        for (size_t i = 0; i < T; i++) {
            uint8_t* at = desks.p + i * each;
            const auto give = [&]<class V>(V*& v, size_t count) {
                v = reinterpret_cast<V*>(at);
                at += (count * sizeof(V) + 63) / 64 * 64;
            };
            Desk d;
            give(d.row, size_t(A));
            give(d.key, C * WIDE);
            give(d.val, C * WIDE);
            give(d.scale, C);
            give(d.length, C / R);
            give(d.query, size_t(H * 2 * R * INDEX));
            give(d.ask, std::max(size_t(R * SOME4 * INDEX), I));
            give(d.alpha, size_t(H * R));
            give(d.score, I * R);
            give(d.best, size_t(R * choice));
            desk.push_back(d);
        }
    }

    void run() {
        z.work = Map(); // the rows of a pass before
        if (z.lent) m.store->give(std::exchange(z.lent, 0), Store::ROWS);
        net.forget(INPUT, blocks); // of a longer text
        const size_t N = size_t(n), T = z.arena.size();
        for (int b = 0; b < blocks; b++) input.push_back(&net.sheet(INPUT, b, high(b), D));
        for (auto* v : {&sizes, &after}) v->resize(N * BRANCHES);
        for (auto* v : {&enters, &query, &mid, &grow}) v->resize(N);
        given.resize(N * GROUPS);
        taken.resize(N * size_t(all.slots));
        share.resize(taken.size());
        states = Map(N * size_t(BRANCHES * D) * 2);
        sums = Map(N * size_t(D) * 4);
        room = Map((T * size_t(BRANCHES * D + BRANCHES) + size_t(BLOCK) * all.wa) * 4);
        part.h = reinterpret_cast<float*>(room.p);
        part.a = part.h + T * size_t(BRANCHES * D);
        part.after = part.a + size_t(BLOCK) * all.wa;
        part.angle.resize(size_t(BLOCK) * 6 * Deep::PAIRS);
        part.part.assign(1, {all.part[0].s, 0, 0, all.part[0].sums, {}});
        prepare();
        if (m.feed) m.feed->start(0);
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
            if (auto* const seen = all.line[0].s->seen) seen->store(all.line[0].pos + int(int64_t(n) * (l + 1) / (L + 1)), std::memory_order_relaxed);
        }
        m.helped += n;
        all.part[0].sums = std::move(part.part[0].sums);
        all.line.resize(size_t(kept));
        all.count();
    }
};

void Deep::sweep(const int32_t* cancel) {
    Dive(*this, cancel).run();
    end();
}

int Deep::most(int left) {
    static constexpr int LEAST = 2 * Bridge::BLOCK;
    if (unaided || left < LEAST || D > 8192 || D % 64 || Q > Bridge::INNER || P != DeepLayerFile::PARTS || K > 8192 || P * rank > 16384 || int(m.h.experts) > 1024 ||
        m.flags & ZD_SCALAR || !m.bridge() || !m.bridge()->good())
        return m.batch;
    if (!m.feed) return left;
    // The conversation needs memory for these tokens, too.
    const size_t have = m.store->spare() + m.bridge()->kept(), base = Dive::fixed(*this) + size_t(4 << 20),
                 each = Dive::line(*this) + m.shape->bytes / R + m.shape->state_bytes() / Past::EVERY + 1;
    const int64_t fit = have > base ? int64_t((have - base) / each) / Bridge::BLOCK * Bridge::BLOCK : 0;
    return fit < LEAST ? m.batch : int(std::min<int64_t>(left, fit));
}
#else
void Deep::sweep(const int32_t*) {}
int Deep::most(int) { return m.batch; }
#endif
} // namespace
} // namespace zd
