// The attention of a long text on the processor, for whole.hpp and dive.hpp. Up to 32 queries at a time look at a span of positions,
// whose keys and values are unpacked.
#pragma once
#include "blocks.hpp"
#include "soft.hpp"

namespace zd {
namespace {
#ifdef __aarch64__
struct Gaze {
    static constexpr int SPAN = 1024; // positions that a thread sees at a time, so they do not leave its cache
    // One digit is enough for weights that are no larger than this part of all.
    static constexpr float FLAT = .04f;

    // Keys and values in panels of 32 positions.
    struct Keys {
        const int8_t *key, *val; // [panels][hd/4][32][4], [hd/32][..][8][32][4]
        size_t half;             // from 32 dimensions of the values to the next ones
        const float *ks, *vs;    // the scales of the positions
        const float* length;     // of a panel: the length of the longest key, as whole numbers
    };

    // What a thread needs for some groups of 32 queries.
    struct Desk {
        uint8_t* query;      // [groups][2][hd/4][16 queries][2 digits][4]
        int8_t* digit;       // the same before it is packed
        int16_t* score;      // see soft.hpp
        int16_t* ks;         // the scales of the positions, relative to the largest ones
        float16_t* vs;
        Digits weights;
        // Of every query: the sums, its size, the exponent that all weights so far are relative to, and the sum of these weights.
        // length: of the longest query of a group.
        float *sum, *alpha, *top, *weight, *length;
    };

    const Isa& isa;
    const int hd, groups;
    Map memory;
    std::vector<Desk> desk;

    Gaze(const Isa& i, int size, int most, size_t threads) : isa(i), hd(size), groups(most), memory(bytes(size, most) * threads) {
        const size_t rows = size_t(groups * R), wide = size_t(hd);
        for (size_t t = 0; t < threads; t++) {
            uint8_t* p = memory.p + t * bytes(hd, groups);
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

    // Bytes of a Desk.
    static size_t bytes(int hd, int groups) {
        const size_t rows = size_t(groups * R), wide = size_t(hd);
        return 2 * rows * wide + size_t(2 * R) * wide + size_t(SPAN) * (5 * size_t(R) + 4) + size_t(SPAN / R) * 2 + rows * (wide + 4) * 4 + 12 * 64;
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

    // Every group of cores has one matrix unit. That of the slow ones is no faster than two of them without it, so only one
    // uses it.
    struct Unit {
        std::atomic<bool>* taken = nullptr;
        bool use;
        Unit(const Isa& isa, std::atomic<bool>& slow) : use(isa.match) {
            if (!use || !Power::slow()) return;
            use = !slow.exchange(true, std::memory_order_acquire);
            if (use) taken = &slow;
        }
        ~Unit() {
            if (taken) taken->store(false, std::memory_order_release);
        }
    };
    std::atomic<bool> slow{false};

    // The products of 32 queries in two halves with `panels` of keys, without the last `less` bits.
    void match(const uint8_t* query, int size, const int8_t* key, int panels, int less, int16_t* o) {
        const Unit now(isa, slow);
        for (int i = 0; i < 2; i++)
            (now.use ? isa.match : soft_match)(query + size_t(i * R) * size_t(size), size_t(size), key, size_t(panels), less, o + i * R * R / 2);
    }
    // No product can be longer than both vectors, so 15 bits are enough for what this leaves of it.
    static int spare(float lengths) { return std::clamp(std::ilogb(std::max(1.f, 1.01f * lengths / 16383.f)) + 1, 1, Isa::SHORTER); }

    // Up to 32 vectors as two digits each. alpha: receives what their products are multiplied with. Returns the longest length.
    template <class Fn> float pack(int k, int size, int8_t* digit, uint8_t* query, float* alpha, float root, Fn&& vector) {
        if (k < R) std::memset(digit, 0, size_t(2 * R * size));
        float most = 0;
        for (int i = 0; i < R; i++) {
            int8_t* const to = digit + 2 * i * size;
            alpha[i] = 0;
            if (i >= k) continue;
            const float* const v = vector(i);
            const float one = digits(v, to, to + size, size);
            F sum = vdupq_n_f32(0);
            for (int d = 0; d < size; d += 4) sum = vfmaq_f32(sum, vld1q_f32(v + d), vld1q_f32(v + d));
            most = std::max(most, std::sqrt(vaddvq_f32(sum)) / one);
            alpha[i] = one * root;
        }
        for (int i = 0; i < 2; i++) isa.pack(reinterpret_cast<uint8_t*>(digit) + i * R * size, R, size_t(size), query + size_t(i * R) * size_t(size));
        return most;
    }

    // Queries of group h. vector(i): their numbers.
    template <class Fn> void ask(Desk& o, int h, int k, float root, Fn&& vector) {
        o.length[h] = pack(k, hd, o.digit, o.query + size_t(2 * h * R) * size_t(hd), o.alpha + h * R, root, vector);
    }
    void begin(Desk& o, int count) { // of groups
        const int rows = count * R;
        std::fill_n(o.sum, size_t(rows) * size_t(hd), 0.f);
        std::fill_n(o.top, rows, -std::numeric_limits<float>::infinity());
        std::fill_n(o.weight, rows, 0.f);
    }

    // c positions for the first k queries of each group. Their weights are whole numbers relative to the largest one there, so the
    // products are exact. The sums of all spans are added as numbers.
    void look(Desk& o, int count, int k, const Keys& q, int c, const Sight& see, int32_t* acc) {
        const auto whole = [](F v) { return vqmovn_s32(vcvtnq_s32_f32(vmulq_n_f32(v, 32767.f))); };
        const float ks = relative(q.ks, c, see.panels * R, [&](int i, F a, F b) { vst1q_s16(o.ks + i, vcombine_s16(whole(a), whole(b))); }),
                    vs = relative(q.vs, c, see.panels * R, [&](int i, F a, F b) { vst1q_f16(o.vs + i, vcombine_f16(vcvt_f16_f32(a), vcvt_f16_f32(b))); }),
                    length = *std::max_element(q.length, q.length + see.panels);
        for (int h = 0; h < count; h++) {
            int16_t top[R];
            float16_t by[R];
            float sum[R], peak[R], worth[R];
            const int less = spare(length * o.length[h]);
            const float step = ks * float(1 << less) * 32768.f / 32767.f;
            match(o.query + size_t(2 * h * R) * size_t(hd), hd, q.key, see.panels, less, o.score);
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
            for (int d = 0; d < hd / R; d++) {
                const int8_t* const values = q.val + size_t(d) * q.half;
                {
                    const Unit now(isa, slow);
                    (now.use ? isa.blend : soft_blend)(o.weights.low, values, o.weights.panel, o.weights.count, acc);
                }
                for (int i = 0; i < k; i++) {
                    float* const to = o.sum + size_t(h * R + i) * size_t(hd) + d * R;
                    for (int f = 0; f < R; f += 4) vst1q_f32(to + f, vfmaq_n_f32(vld1q_f32(to + f), vcvtq_f32_s32(vld1q_s32(acc + i * R + f)), worth[i]));
                    if (o.weights.highs[i]) soft_highs(o.weights.high + size_t(i) * size_t(8 * see.panels), o.weights.highs[i], values, to, worth[i]);
                }
            }
        }
    }

    // What a query gets. sink: the score of a vector of zeros, or null.
    void give(const Desk& o, int row, const float* sink, float* to) const {
        float weight = o.weight[row], by = 1;
        if (sink) {
            if (*sink > o.top[row])
                weight = weight * (by = exp(o.top[row] - *sink)) + 1;
            else
                weight += exp(*sink - o.top[row]);
        }
        const float* const v = o.sum + size_t(row) * size_t(hd);
        for (int d = 0; d < hd; d += 4) vst1q_f32(to + d, vmulq_n_f32(vld1q_f32(v + d), by / weight));
    }

    // Up to 32 vectors of bytes as a panel of keys, and as one of values if val is not null.
    static void turn(const int8_t* const* x, int count, int size, int8_t* key, int8_t* val, size_t half) {
        static const int8_t none[1024] = {};
        for (int i = 0; i < R; i += 4) {
            const int8_t* v[4];
            for (int j = 0; j < 4; j++) v[j] = i + j < count ? x[i + j] : none;
            for (int d = 0; d < size; d += 16) {
                int8x16_t a[4];
                for (int j = 0; j < 4; j++) a[j] = vld1q_s8(v[j] + d);
                const auto four = [](int8x16_t s) { return vreinterpretq_s32_s8(s); };
                const int32x4x2_t s = vtrnq_s32(four(a[0]), four(a[1])), t = vtrnq_s32(four(a[2]), four(a[3]));
                int8_t* const to = key + size_t(d) * R + 4 * i;
                const auto put = [&](int g, int32x4_t u) { vst1q_s8(to + 4 * R * g, vreinterpretq_s8_s32(u)); };
                put(0, vcombine_s32(vget_low_s32(s.val[0]), vget_low_s32(t.val[0])));
                put(1, vcombine_s32(vget_low_s32(s.val[1]), vget_low_s32(t.val[1])));
                put(2, vcombine_s32(vget_high_s32(s.val[0]), vget_high_s32(t.val[0])));
                put(3, vcombine_s32(vget_high_s32(s.val[1]), vget_high_s32(t.val[1])));
                if (!val) continue;
                const int8x16x4_t all = {a[0], a[1], a[2], a[3]};
                vst4q_s8(val + size_t(d / R) * half + size_t(i / 4) * 4 * R + size_t(d % R) * 4, all);
            }
        }
    }
    static float length(const int8_t* x, int size) {
        int32x4_t s = vdupq_n_s32(0);
        for (int d = 0; d < size; d += 16) s = vdotq_s32(s, vld1q_s8(x + d), vld1q_s8(x + d));
        return std::sqrt(float(vaddvq_s32(s)));
    }
};
#endif
} // namespace
} // namespace zd
