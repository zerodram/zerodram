// A long text through a model whose layers are an attention and a feed-forward network or experts, on the neural engine and the
// processor together, see blocks.hpp. engine.cpp includes this after decoder.hpp.
//
// The processor computes the attention. It unpacks the keys and values of a layer once for all rows, and every thread sees only
// some of them at a time, so they do not leave its cache.
#pragma once
#include "blocks.hpp"
#include "soft.hpp"

namespace zd {
namespace {
#ifdef __aarch64__
struct Whole : Blocks {
    enum { IN = 120, RAW, MIXED, OUT, INPUT, SCORES, UNITS, SUMS, GATES }; // what a sheet is for. The last one: and those that follow
    static constexpr int SPAN = 1024; // positions that a thread sees at a time
    // One digit is enough for weights that are no larger than this part of all.
    static constexpr float FLAT = .04f;

    // The keys and values of a head for all positions of a layer. half: from 32 dimensions of the values to the next ones.
    struct Past {
        int8_t *key, *val;
        float *ks, *vs; // the scales of the positions
        float* length;  // of 32 positions: the length of the longest key, as whole numbers
    };

    // What a thread needs for the attention of up to 32 rows with all heads that share keys and values.
    struct Desk {
        uint8_t* query;      // [heads][2][hd/4][16 rows][2 digits][4]
        int8_t* digit;       // the same before it is packed
        int16_t* score;      // see soft.hpp
        int16_t* ks;         // the scales of the positions, relative to the largest ones
        float16_t* vs;
        Digits weights;
        // Of every head and row: the sums, the size of the query, the exponent that all weights so far are relative to, and
        // the sum of these weights. length: of the longest query of 32 rows.
        float *sum, *alpha, *top, *weight, *length;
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
    std::vector<Desk> desk;
    Map state, room, seen, desks; // [n][D], rows of `part`, `past`, `desk`
    size_t half = 0;
    std::vector<Decoder::Line> left; // rows with a result: the last layer goes on with these alone
    std::vector<float> x, w;         // their state, and their queries

    const Bridge::Text text; // the first one to go: it waits for the engine

    Whole(Decoder& d, const int32_t* stop)
        : Blocks(d.m, d.z, d.n, steps(d)), all(d), part(d.m, d.z), s(*d.line[0].s), D(d.D), M(d.M), G(d.G), E(int(m.h.experts)), hd(d.hd), A(d.A),
          W(d.width),
          text(net, m.feed ? &m.purse : nullptr, fixed(d) + size_t(blocks * BLOCK) * line(d) + size_t(d.line[0].pos) * unpacked(d), stop) {}

    // Blocks on their way at the same time. Those of a large feed-forward network need much memory.
    static int steps(const Decoder& d) { return d.m.h.experts ? 4 : 3; }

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
        return (high * row + table) * 2 + size_t(BLOCK) * W * 4 + size_t(d.z.pool.size()) * desktop(d) + (E ? Fleet::bytes(D, M) : 0);
    }

    // Bytes of a Desk.
    static size_t desktop(const Decoder& d) {
        const size_t rows = size_t(d.group * R), wide = size_t(d.hd);
        return 2 * rows * wide + size_t(2 * R) * wide + size_t(SPAN) * (5 * size_t(R) + 4) + size_t(SPAN / R) * 2 + rows * (wide + 4) * 4 + 12 * 64;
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
        const size_t bytes = desktop(all), rows = size_t(all.group * R), wide = size_t(hd);
        desks = Map(bytes * z.arena.size());
        for (size_t i = 0; i < z.arena.size(); i++) {
            uint8_t* p = desks.p + i * bytes;
            const auto take = [&]<class T>(T*& at, size_t count) {
                at = reinterpret_cast<T*>(p);
                p += (count * sizeof(T) + 63) / 64 * 64;
            };
            Desk o;
            take(o.query, 2 * rows * wide);
            take(o.digit, size_t(2 * R) * wide);
            take(o.score, size_t(SPAN * R));
            take(o.ks, size_t(SPAN));
            take(o.vs, size_t(SPAN));
            take(o.weights.low, size_t(SPAN * R));
            take(o.weights.panel, size_t(SPAN / R));
            take(o.weights.high, size_t(SPAN / 4 * R));
            take(o.sum, rows * wide);
            for (float** v : {&o.alpha, &o.top, &o.weight, &o.length}) take(*v, rows);
            desk.push_back(o);
        }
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

    // e to the power of v, which is at most 0.
    static float exp(float v) { return vgetq_lane_f32(power(vdupq_n_f32(v * 1.44269504f)), 0); }
    static void scaled(float* v, float by, int count) {
        for (int d = 0; d < count; d += 4) vst1q_f32(v + d, vmulq_n_f32(vld1q_f32(v + d), by));
    }

    // n scales relative to the largest one, which it returns, and zeros up to `end`.
    template <class Fn> static float relative(const float* x, int n, int end, Fn&& put) {
        const float most = std::max(1e-30f, *std::max_element(x, x + n));
        for (int i = 0; i < end; i += 8) {
            float in[8];
            for (int j = 0; j < 8; j++) in[j] = i + j < n ? x[i + j] / most : 0;
            put(i, vld1q_f32(in), vld1q_f32(in + 4));
        }
        return most;
    }

    // The products of soft.hpp, for processors without a matrix unit too.
    void match(const uint8_t* q, const int8_t* keys, int panels, int less, int16_t* o, int32_t* acc) const {
        if (m.isa->match) return m.isa->match(q, size_t(hd), keys, size_t(panels), less, o);
        const int32x4_t by = vdupq_n_s32(-less);
        for (int p = 0; p < panels; p++, o += R * R) {
            m.isa->pairs(q, R, size_t(hd), keys + size_t(p * R) * size_t(hd), 1, acc);
            const auto shorter = [&](int i) { return vqmovn_s32(vrshlq_s32(vld1q_s32(acc + i), by)); };
            for (int i = 0; i < R * R / 2; i += 8) vst1q_s16(o + i, vcombine_s16(shorter(i), shorter(i + 4)));
        }
    }
    void blend(const Digits& from, const int8_t* values, int32_t* o, int32_t* acc) const {
        if (m.isa->blend) return m.isa->blend(from.low, values, from.panel, from.count, o);
        std::fill_n(o, R * R, 0);
        for (size_t p = 0; p < from.count; p++) {
            const int8_t* const v = values + size_t(from.panel[p]) * R * R;
            // Two products of seven bits and of the last one.
            for (int bit = 0; bit < 2; bit++) {
                alignas(16) uint8_t digit[R * R];
                for (int i = 0; i < R * R; i += 16) {
                    const uint8x16_t v8 = vld1q_u8(from.low + p * R * R + i);
                    vst1q_u8(digit + i, bit ? vshrq_n_u8(v8, 7) : vandq_u8(v8, vdupq_n_u8(127)));
                }
                m.isa->scores(digit, R, R, v, 1, acc);
                for (int i = 0; i < R * R; i += 4) vst1q_s32(o + i, vmlaq_n_s32(vld1q_s32(o + i), vld1q_s32(acc + i), bit ? 128 : 1));
            }
        }
    }

    // Rows r .. e-1 of the block, at most 32, with the heads that share the keys and values j. The weights of SPAN positions are
    // whole numbers relative to the largest one there, so their products are exact. The sums of all these are added as numbers.
    void attention(int l, int r, int e, int j, int id) {
        const Past& q = past[size_t(j)];
        Desk& o = desk[size_t(id)];
        int32_t *const acc = z.arena[size_t(id)].acc, *const more = acc + R * R;
        const int k = e - r, group = all.group, window = m.sight(l), end = part.line[size_t(e - 1)].pos + 1;
        const float16_t* const sink = m.l[size_t(l)].sink;
        const auto last = [&](int i) { return part.line[size_t(r + i)].pos + 1; };
        for (int h = 0; h < group; h++) {
            if (k < R) std::memset(o.digit, 0, size_t(2 * R * hd));
            float most = 0;
            for (int i = 0; i < R; i++) {
                int8_t* const to = o.digit + 2 * i * hd;
                float& alpha = o.alpha[h * R + i];
                alpha = 0;
                if (i >= k) continue;
                const float* const v = part.head(r + i, j * group + h);
                const float one = digits(v, to, to + hd, hd);
                F sum = vdupq_n_f32(0);
                for (int d = 0; d < hd; d += 4) sum = vfmaq_f32(sum, vld1q_f32(v + d), vld1q_f32(v + d));
                most = std::max(most, std::sqrt(vaddvq_f32(sum)) / one);
                alpha = one * all.root;
            }
            o.length[h] = most;
            for (int i = 0; i < 2; i++) m.isa->pack(reinterpret_cast<uint8_t*>(o.digit) + i * R * hd, R, size_t(hd), o.query + size_t((2 * h + i) * R) * size_t(hd));
        }
        const int rows = group * R;
        std::fill_n(o.sum, size_t(rows) * size_t(hd), 0.f);
        std::fill_n(o.top, rows, -std::numeric_limits<float>::infinity());
        std::fill_n(o.weight, rows, 0.f);
        for (int at = window ? std::max(0, last(0) - window) / R * R : 0; at < end; at += SPAN) {
            const int c = std::min(SPAN, end - at);
            Sight see;
            see.panels = (c + R - 1) / R;
            for (int i = 0; i < R; i++) {
                see.to[i] = i < k ? std::clamp(last(i) - at, 0, c) : 0;
                see.from[i] = window && i < k ? std::clamp(last(i) - window - at, 0, see.to[i]) : 0;
            }
            const auto whole = [](F v) { return vqmovn_s32(vcvtnq_s32_f32(vmulq_n_f32(v, 32767.f))); };
            const float ks = relative(q.ks + at, c, see.panels * R, [&](int i, F a, F b) { vst1q_s16(o.ks + i, vcombine_s16(whole(a), whole(b))); }),
                        vs = relative(q.vs + at, c, see.panels * R, [&](int i, F a, F b) { vst1q_f16(o.vs + i, vcombine_f16(vcvt_f16_f32(a), vcvt_f16_f32(b))); }),
                        length = *std::max_element(q.length + at / R, q.length + at / R + see.panels);
            for (int h = 0; h < group; h++) {
                int16_t top[R];
                float16_t by[R];
                float sum[R], peak[R], worth[R];
                // No product can be longer than both vectors, so 15 bits are enough for what this leaves of it.
                const int less = std::clamp(std::ilogb(std::max(1.f, 1.01f * length * o.length[h] / 16383.f)) + 1, 1, Isa::SHORTER);
                const float step = ks * float(1 << less) * 32768.f / 32767.f;
                for (int i = 0; i < 2; i++) match(o.query + size_t((2 * h + i) * R) * size_t(hd), q.key + size_t(at) * size_t(hd), see.panels, less, o.score + i * R * R / 2, acc);
                soft_scores(o.score, o.ks, see, top);
                for (int i = 0; i < R; i++) by[i] = float16_t(std::min(o.alpha[h * R + i] * step * 1.44269504f, 65504.f)); // the logarithm of e
                soft_powers(o.score, o.vs, see, top, by, sum, peak);
                for (int i = 0; i < R; i++) {
                    worth[i] = by[i] = 0;
                    if (i >= k || see.from[i] == see.to[i]) continue;
                    const int row = h * R + i;
                    const float own = o.alpha[row] * step * float(top[i]);
                    float &best = o.top[row], &weight = o.weight[row], here = 1;
                    if (own > best) {
                        const float fade = exp(best - own);
                        scaled(o.sum + size_t(row) * size_t(hd), fade, hd);
                        weight *= fade;
                        best = own;
                    } else
                        here = exp(own - best);
                    here /= SOFT;
                    weight += here * sum[i];
                    // One digit is enough if none of these weights stands out.
                    by[i] = float16_t(std::min((here * peak[i] < FLAT * weight ? 254.f : 16240.f) / std::max(peak[i], 1e-3f), 65504.f));
                    worth[i] = here * vs / float(by[i]);
                }
                soft_digits(o.score, by, see.panels, o.weights);
                for (int d = 0; d < 2 * all.S; d++) {
                    const int8_t* const values = q.val + size_t(d) * half + size_t(at) * R;
                    blend(o.weights, values, acc, more);
                    for (int i = 0; i < k; i++) {
                        float* const to = o.sum + size_t(h * R + i) * size_t(hd) + d * R;
                        for (int f = 0; f < R; f += 4) vst1q_f32(to + f, vfmaq_n_f32(vld1q_f32(to + f), vcvtq_f32_s32(vld1q_s32(acc + i * R + f)), worth[i]));
                        if (o.weights.highs[i]) soft_highs(o.weights.high + size_t(i) * size_t(8 * see.panels), o.weights.highs[i], values, to, worth[i]);
                    }
                }
            }
        }
        for (int h = 0; h < group; h++)
            for (int i = 0; i < k; i++) {
                const int row = h * R + i;
                float weight = o.weight[row], by = 1;
                if (sink) { // a vector of zeros with a score of its own
                    const float own = float(sink[j * group + h]);
                    if (own > o.top[row])
                        weight = weight * (by = exp(o.top[row] - own)) + 1;
                    else
                        weight += exp(own - o.top[row]);
                }
                const float* const v = o.sum + size_t(row) * size_t(hd);
                float* const to = part.head(r + i, j * group + h);
                for (int d = 0; d < hd; d += 4) vst1q_f32(to + d, vmulq_n_f32(vld1q_f32(v + d), by / weight));
            }
    }

    // ------------------------------------------------------------------------------------------------ the steps of a block
    int64_t enter(int b, int l, const Table& t) {
        const Layer& f = m.l[size_t(l)];
        const Sheet& to = net.sheet(IN, b % slots, t.parts * high(b), D / t.parts);
        each(b, [&](int r, int i) {
            float v[8192];
            Range none;
            if (!l) {
                try {
                    all.token(all.line[size_t(r)].token, row(r));
                } catch (...) {
                    all.broken = true;
                    return;
                }
            }
            norm(row(r), f.h1, f.z1, v, 1, D, m.h.eps, &none);
            first[size_t(r)] = send(v, D, to, t.parts, i);
        });
        need(!all.broken, "the weight file is damaged or cannot be read");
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
            for (int d = 0; d < A; d += 4) vst1q_f32(v + d, vsubq_f32(vmulq_f32(vld1q_f32(v + d), load(f.ao + d)), load(f.zo + d)));
            mixed[size_t(r)] = send(v, A, to, out->parts, i);
        });
        return start(*out, to, sheet(OUT, b, *out));
    }

    // Adds a result to the rows.
    void add(const Table& t, const Sheet& y, int i, float by, float* to) const {
        float v[8192];
        fetch(t, y, i, by, v);
        for (int d = 0; d < D; d += 4) vst1q_f32(to + d, vaddq_f32(vld1q_f32(to + d), vld1q_f32(v + d)));
    }

    // The inputs of the second half of a layer.
    void merge(int b, int l, const Table& out, const Sheet& to, int parts) {
        const Layer& f = m.l[size_t(l)];
        const Sheet& y = sheet(OUT, b, out);
        each(b, [&](int r, int i) {
            float v[8192];
            Range none;
            add(out, y, i, mixed[size_t(r)], row(r));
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
            float score[1024 + R];
            fetch(router, y, i, grow[size_t(r)], score);
            F most = vdupq_n_f32(0);
            for (int e = 0; e < router.columns; e += 4) most = vmaxq_f32(most, vabsq_f32(vld1q_f32(score + e)));
            if (!(vmaxvq_f32(most) < 1e30f)) {
                bad = true;
                return;
            }
            all.choose(score, 1, m.without(l), &pick[size_t(r) * size_t(K)], &share[size_t(r) * size_t(K)]);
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
            float v[WIDEST], h[16384];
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
                                each(b, [&](int r, int i) { add(t[2], y, i, unit[size_t(r)], row(r)); });
                                return 0;
                            }});
        }
        net.chain(blocks, slots, step);
    }

    void experts(int l) {
        net.x = input;
        net.grow = grow;
        all.net = &net;
        all.mixture(l, E, pick.data(), share.data(), nullptr);
        all.net = nullptr;
        m.store->sure(!all.broken);
    }

    void run() {
        z.work = Map(); // the rows of a pass before
        if (z.lent) m.store->give(std::exchange(z.lent, 0), Store::ROWS);
        net.forget(INPUT, std::max(blocks, slots)); // of a longer text
        prepare();
        if (m.feed) m.feed->start(0);
        const int L = int(m.h.layers);
        for (int l = 0; l < L; l++) {
            need(l != 1 || !m.fault.exchange(false, std::memory_order_relaxed), "interrupted");
            layer(l, l + 1 == L);
            if (E && l + 1 < L) experts(l);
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
    if (unaided || m.h.kind != 2 || left < LEAST || D > 8192 || D % 64 || M > 16384 || M % 64 || A % 64 || m.h.experts > 1024 || m.card || m.aide ||
        m.flags & ZD_SCALAR || !m.bridge() || !m.bridge()->good())
        return 0;
    if (!m.feed) return left;
    // The conversation needs memory for these tokens, too.
    const size_t talk = s.file < 0 ? 0 : m.segment / R + 1, each = Whole::line(*this) + talk,
                 have = m.purse.spare() + m.bridge()->kept() + s.lent, base = Whole::fixed(*this) + size_t(4 << 20) + size_t(from) * (Whole::unpacked(*this) + talk);
    const int64_t fit = have > base ? int64_t((have - base) / each) / Bridge::BLOCK * Bridge::BLOCK : 0;
    return fit < LEAST ? 0 : int(std::min<int64_t>(left, fit));
}
#else
void Decoder::sweep(Spill*, const int32_t*) {}
int Decoder::most(zd_session&, int, int) { return 0; }
#endif
} // namespace
} // namespace zd
