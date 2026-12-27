// The recurrence of a long text, for sweep.hpp. A layer does here what flows() and recur() of hybrid.hpp do, but for a thousand
// rows, and with numbers that come from the neural engine and go back to it.
//
// A head never needs another one. So a thread takes a head through all rows of a block, 32 at a time: that is how long the
// tokens wait until they become a part of the state. Everything that it needs for them fits into the fastest memory. Of the
// 32 tokens each one changes what the next ones find. But that is a triangular system of equations, and its inverse, which
// is small, gives the answer for all of them with one product.
#pragma once
#include "hybrid.hpp"

#ifdef __aarch64__
namespace zd {
namespace {
struct Recurrence {
    using B = Bridge;
    static constexpr int UNIT = Hybrid::UNIT, KEEP = Hybrid::KEEP, RING = Hybrid::RING, TAPS = Hybrid::TAPS;

    // Results of the engine: a number is y * scale * by + bias, by: of its row.
    struct Results {
        const B::Sheet& y;
        const float *scale, *bias, *by;

        // Some columns of a row.
        void operator()(int r, int from, int count, float* o) const {
            const float16_t* const v = B::row(y, r) + from;
            const float u = by[r];
            for (int d = 0; d < count; d += 8) {
                const float16x8_t x = vld1q_f16(v + d);
                vst1q_f32(o + d, vfmaq_f32(vld1q_f32(bias + from + d), vcvt_f32_f16(vget_low_f16(x)), vmulq_n_f32(vld1q_f32(scale + from + d), u)));
                vst1q_f32(o + d + 4, vfmaq_f32(vld1q_f32(bias + from + d + 4), vcvt_high_f32_f16(x), vmulq_n_f32(vld1q_f32(scale + from + d + 4), u)));
            }
        }
    };

    Hybrid& all;
    zd_model& m;
    const Hybrid::Part& q;
    const Flow& past;
    const int K, V, twins, wide;
    Map room;                  // [V][128][128]: the states of the layer, each divided by its size
    std::vector<float> factor; // [V]: these sizes
    const HybridLayer* f = nullptr;
    FlowPlace p{};

    explicit Recurrence(Hybrid& h)
        : all(h), m(h.m), q(h.part[0]), past(Hybrid::flow(h.part[0].s)), K(h.K), V(h.V), twins(h.m.hy.twins), wide(h.wide),
          room(size_t(V * UNIT * UNIT) * 4), factor(size_t(V), 1.f) {}

    float* matrix(int h) { return reinterpret_cast<float*>(room.p) + size_t(h) * UNIT * UNIT; }

    // A layer begins.
    void start(int l) {
        f = &m.hybrid[size_t(l)];
        p = all.place(l);
        std::fill(factor.begin(), factor.end(), 1.f);
        const Flow::State& s = q.state[0];
        all.z.pool.run(V, [&](int h, int) {
            if (s.at)
                Hybrid::wider(Flow::matrix(p, s.p(), h), UNIT * UNIT, matrix(h));
            else
                std::fill_n(matrix(h), UNIT * UNIT, 0.f);
        });
    }

    // Working space of a thread. t, u: tokens of the 32.
    struct Desk {
        float in[KEEP + R][UNIT]; // what a convolution reads
        float taps[TAPS][UNIT];
        float key[R][UNIT], ask[R][UNIT];
        float turned[UNIT][2 * R]; // the keys, and the queries
        float fit[2 * R][R];       // the products of both with the keys
        float found[2 * R][UNIT];  // what the state has for both
        float left[R][R];          // [t][u]: how much of what u has added is left at t
        float solve[R][R];         // the inverse of the equations
        float much[R][R];          // how much t gets of what u has added
        float back[R][R];          // one of the two, turned
        float right[R][UNIT], news[R][UNIT], out[R][UNIT], gate[UNIT];
        float step[R], decay[R], beta[R], rate[R], sum[R];
        std::vector<float> tail;   // [2 + twins][KEEP][128]: the last inputs of the convolutions
        std::vector<float> value;  // [twins][32][128]
    };

    // Vector number g of the rows [0, c) of these 32 after its convolution, see Hybrid::flows. last: the inputs before.
    void unit(int g, const Results& y, int r, int c, float* last, Desk& o, float (*to)[UNIT]) const {
        const int from = g * UNIT;
        std::memcpy(o.in, last, KEEP * UNIT * 4);
        for (int i = 0; i < c; i++) {
            float* const v = o.in[KEEP + i];
            y(r + i, from, UNIT, v);
            for (int d = 0; d < UNIT; d += 4) vst1q_f32(v + d, rounded(vld1q_f32(v + d)));
        }
        std::memcpy(last, o.in[c], KEEP * UNIT * 4);
        for (int j = 0; j < TAPS; j++) Hybrid::wider(f->conv + j * wide + from, UNIT, o.taps[j]);
        for (int i = 0; i < c; i++) {
            float* const v = to[i];
            for (int d = 0; d < UNIT; d += 4) {
                F s = vmulq_f32(vld1q_f32(o.in[i] + d), vld1q_f32(o.taps[0] + d));
                UNROLL
                for (int j = 1; j < TAPS; j++) s = vfmaq_f32(s, vld1q_f32(o.in[i + j] + d), vld1q_f32(o.taps[j] + d));
                vst1q_f32(v + d, silu(s));
            }
            if (g >= 2 * K) continue;
            const float s = all.inverse(v, UNIT, 1) * (g < K ? Hybrid::root8 : 1.f);
            for (int d = 0; d < UNIT; d += 4) vst1q_f32(v + d, vmulq_n_f32(vld1q_f32(v + d), s));
        }
    }

    // Columns of `turned` from rows [t][128].
    static void turn(const float (*v)[UNIT], float (*o)[2 * R], int from) {
        for (int t = 0; t < R; t += 4)
            for (int d = 0; d < UNIT; d += 4) {
                const F a = vld1q_f32(v[t] + d), b = vld1q_f32(v[t + 1] + d), c = vld1q_f32(v[t + 2] + d), e = vld1q_f32(v[t + 3] + d);
                const F i = vzip1q_f32(a, c), j = vzip2q_f32(a, c), k = vzip1q_f32(b, e), l = vzip2q_f32(b, e);
                vst1q_f32(o[d] + from + t, vzip1q_f32(i, k));
                vst1q_f32(o[d + 1] + from + t, vzip2q_f32(i, k));
                vst1q_f32(o[d + 2] + from + t, vzip1q_f32(j, l));
                vst1q_f32(o[d + 3] + from + t, vzip2q_f32(j, l));
            }
    }

    void sums(const float* x, size_t xs, int rows, const float* s, size_t ss, int columns, int inner, float* o, size_t os, bool add) const {
        (m.isa->sums ? m.isa->sums : Hybrid::sums4)(x, xs, rows, s, ss, columns, inner, o, os, add);
    }

    static void turn(const float (*v)[R], float (*o)[R]) {
        for (int t = 0; t < R; t += 4)
            for (int d = 0; d < R; d += 4) {
                const F a = vld1q_f32(v[t] + d), b = vld1q_f32(v[t + 1] + d), c = vld1q_f32(v[t + 2] + d), e = vld1q_f32(v[t + 3] + d);
                const F i = vzip1q_f32(a, c), j = vzip2q_f32(a, c), k = vzip1q_f32(b, e), l = vzip2q_f32(b, e);
                vst1q_f32(o[d] + t, vzip1q_f32(i, k));
                vst1q_f32(o[d + 1] + t, vzip2q_f32(i, k));
                vst1q_f32(o[d + 2] + t, vzip1q_f32(j, l));
                vst1q_f32(o[d + 3] + t, vzip2q_f32(j, l));
            }
    }

    static void halves(const float* v, int count, float by, float16_t* o) {
        for (int d = 0; d < count; d += 4) save(o + d, vmulq_n_f32(vld1q_f32(v + d), by));
    }

    // The numbers of the vectors that a key head has: a query, a key, and the values of its value heads.
    int number(int j, int i) const { return i == 0 ? j : i == 1 ? K + j : 2 * K + j * twins + i - 2; }

    // The state of a key head before the token s.at, and what the convolutions need there.
    void store(int j, const Flow::State& s, const Desk& o) {
        for (int h = j * twins; h < (j + 1) * twins; h++) halves(matrix(h), UNIT * UNIT, factor[size_t(h)], Flow::matrix(p, s.p(), h));
        for (int i = 0; i < 2 + twins; i++)
            for (int k = 0; k < KEEP; k++) halves(&o.tail[size_t((i * KEEP + k) * UNIT)], UNIT, 1, past.last(p, s.p(), k) + number(j, i) * UNIT);
    }

    // A key head and its value heads, for a block of rows. at: the position of the first one. What a value head finds goes, times
    // the sigmoid of its gate, to `to`: rows with some of the columns, and `step` further those with the next ones.
    void head(int j, int at, int rows, const Results& y, const B::Sheet& to, int step) {
        thread_local std::unique_ptr<Desk> own;
        if (!own) own = std::make_unique<Desk>();
        Desk& o = *own;
        const int units = 2 + twins, steps = wide + V * UNIT, decays = steps + (V + R - 1) / R * R;
        const Flow::State &first = q.state[0], &last = q.state.back();
        o.tail.resize(size_t(units * KEEP * UNIT));
        o.value.assign(size_t(twins * R * UNIT), 0.f);
        for (int i = 0; i < units; i++)
            for (int k = 0; k < KEEP; k++) Hybrid::wider(past.raw(p, at - KEEP + k) + number(j, i) * UNIT, UNIT, &o.tail[size_t((i * KEEP + k) * UNIT)]);
        for (int r = 0, next; r < rows; r = next) {
            const int pos = at + r, from = pos % R, end = std::min(R, from + rows - r); // of the 32 these rows are [from, end)
            next = r + end - from;
            const Flow::State& now = q.state[size_t((pos - from - first.at) / R)];
            const bool old = now.at;
            if (!from && now.at > first.at && (now.at == last.at || q.keeps(now.at))) store(j, now, o);
            const auto vectors = [&](int i, float* v) {
                unit(number(j, i), y, r, end - from, &o.tail[size_t(i * KEEP * UNIT)], o, reinterpret_cast<float(*)[UNIT]>(v) + from);
            };
            if (end - from < R) {
                std::memset(o.key, 0, sizeof o.key);
                std::memset(o.ask, 0, sizeof o.ask);
                Hybrid::wider(past.near(p, j), from * UNIT, o.key[0]);
            }
            vectors(0, o.ask[0]);
            vectors(1, o.key[0]);
            for (int i = 0; i < twins; i++) vectors(2 + i, &o.value[size_t(i * R * UNIT)]);
            turn(o.key, o.turned, 0);
            turn(o.ask, o.turned, R);
            sums(o.turned[0], 2 * R, 2 * R, o.turned[0], 2 * R, R, UNIT, o.fit[0], R, false);
            for (int i = 0; i < twins; i++) {
                const int h = j * twins + i;
                const float* const value = &o.value[size_t(i * R * UNIT)];
                float &size = factor[size_t(h)], *const sum = o.sum;
                if (old) sums(o.turned[0], 2 * R, 2 * R, matrix(h), UNIT, UNIT, UNIT, o.found[0], UNIT, false);
                for (int t = from; t < end; t++) {
                    float v[8];
                    y(r + t - from, (steps + h) / 8 * 8, 8, v);
                    o.step[t] = v[(steps + h) % 8];
                    y(r + t - from, (decays + h) / 8 * 8, 8, v);
                    o.decay[t] = v[(decays + h) % 8];
                }
                for (int t = 0; t < R; t += 4) {
                    vst1q_f32(o.beta + t, sigmoid(vld1q_f32(o.step + t)));
                    vst1q_f32(o.rate + t, vmulq_n_f32(softplus(vld1q_f32(o.decay + t)), float(f->rate[h])));
                }
                std::memset(o.left, 0, sizeof o.left);
                std::memset(o.solve, 0, sizeof o.solve);
                std::memset(o.much, 0, sizeof o.much);
                if (end - from < R) std::memset(o.right, 0, sizeof o.right);
                // What the tokens before these rows have added is known.
                if (from) {
                    float some[R];
                    std::copy_n(past.sums(p, h), from, sum);
                    Hybrid::fading(sum, sum[from - 1], from, some);
                    std::copy_n(some, from, o.left[from - 1]);
                    Hybrid::wider(past.news(p, h), from * UNIT, o.right[0]);
                    for (int t = 0; t < from; t++) o.solve[t][t] = 1;
                }
                // What t adds is beta (value - all that the state and the tokens before it say about its key).
                for (int t = from; t < end; t++) {
                    const float beta = o.beta[t], once = Hybrid::exponential(o.rate[t]);
                    sum[t] = t ? sum[t - 1] + o.rate[t] : o.rate[t];
                    float *const left = o.left[t], *const line = o.solve[t];
                    if (t)
                        for (int u = 0; u < R; u += 4) vst1q_f32(left + u, vmulq_n_f32(vld1q_f32(o.left[t - 1] + u), once));
                    left[t] = 1;
                    const float all4 = Hybrid::exponential(sum[t]) * size * beta;
                    for (int d = 0; d < UNIT; d += 4) {
                        const F v = vmulq_n_f32(vld1q_f32(value + t * UNIT + d), beta);
                        vst1q_f32(o.right[t] + d, old ? vfmsq_n_f32(v, vld1q_f32(o.found[t] + d), all4) : v);
                    }
                    for (int u = 0; u < t; u++) {
                        const float by = beta * o.fit[t][u] * left[u];
                        for (int d = 0; d <= u; d += 4) vst1q_f32(line + d, vfmsq_n_f32(vld1q_f32(line + d), vld1q_f32(o.solve[u] + d), by));
                    }
                    line[t] = 1;
                    for (int u = 0; u < R; u += 4) vst1q_f32(o.much[t] + u, vmulq_f32(vld1q_f32(left + u), vld1q_f32(o.fit[R + t] + u)));
                }
                turn(o.solve, o.back);
                sums(o.back[0], R, R, o.right[0], UNIT, UNIT, R, o.news[0], UNIT, false);
                turn(o.much, o.back);
                sums(o.back[0], R, R, o.news[0], UNIT, UNIT, R, o.out[0], UNIT, false);
                for (int t = from; t < end; t++) {
                    float* const v = o.out[t];
                    const float all4 = Hybrid::exponential(sum[t]) * size;
                    for (int d = 0; d < UNIT && old; d += 4) vst1q_f32(v + d, vfmaq_n_f32(vld1q_f32(v + d), vld1q_f32(o.found[R + t] + d), all4));
                    const float by = all.inverse(v, UNIT, 1.f / float(UNIT));
                    y(r + t - from, wide + h * UNIT, UNIT, o.gate);
                    float16_t* const x = B::row(to, h * UNIT / to.columns * step + r + t - from) + h * UNIT % to.columns;
                    for (int d = 0; d < UNIT; d += 4) save(x + d, vmulq_f32(vmulq_n_f32(vld1q_f32(v + d), by), sigmoid(vld1q_f32(o.gate + d))));
                }
                if (end == R && now.at != last.at) { // these 32 become a part of the state
                    const float fades = Hybrid::exponential(sum[R - 1]) * size;
                    float* const s = matrix(h);
                    if (!old)
                        size = 1;
                    else if (fades > 1e-10f)
                        size = fades;
                    else {
                        for (int d = 0; d < UNIT * UNIT; d += 4) vst1q_f32(s + d, vmulq_n_f32(vld1q_f32(s + d), fades));
                        size = 1;
                    }
                    for (int t = 0; t < R; t++)
                        for (int d = 0; d < UNIT; d += 4) vst1q_f32(o.right[t] + d, vmulq_n_f32(vld1q_f32(o.news[t] + d), o.left[R - 1][t] / size));
                    sums(o.key[0], UNIT, UNIT, o.right[0], UNIT, UNIT, R, s, UNIT, true);
                } else if (next == rows) { // the next rows or the next tokens need them
                    std::copy_n(sum, end, past.sums(p, h));
                    halves(o.news[0], end * UNIT, 1, past.news(p, h));
                    halves(o.key[0], end * UNIT, 1, past.near(p, j));
                }
            }
        }
        for (int t = std::max(0, rows - RING); t < rows; t++)
            for (int i = 0; i < units; i++) {
                float v[UNIT];
                y(t, number(j, i) * UNIT, UNIT, v);
                halves(v, UNIT, 1, past.raw(p, at + t) + number(j, i) * UNIT);
            }
    }
};
} // namespace
} // namespace zd
#endif
