#include "soft.hpp"
#ifdef __aarch64__
#include <algorithm>
#include <arm_neon.h>

namespace zd {
namespace {
using H = float16x8_t;

// 2^(x+12) for x down to -26, and what is below counts as -26.
inline H lifted(H x) {
    x = vmaxq_f16(x, vdupq_n_f16(-14.f));
    const H r = vdupq_n_f16(1536.f), b = vaddq_f16(x, r), f = vsubq_f16(x, vsubq_f16(b, r));
    H p = vfmaq_f16(vdupq_n_f16(.24022651f), vdupq_n_f16(.05550411f), f);
    p = vfmaq_f16(vdupq_n_f16(.69314718f), p, f);
    p = vfmaq_f16(vdupq_n_f16(1.f), p, f);
    return vreinterpretq_f16_s16(vaddq_s16(vreinterpretq_s16_f16(p), vshlq_n_s16(vreinterpretq_s16_f16(b), 10)));
}

// Whether a row sees the positions at .. at+7.
inline uint16x8_t seen(const Sight& g, int row, int at) {
    static const int16_t lane[8] = {0, 1, 2, 3, 4, 5, 6, 7};
    const int16x8_t p = vaddq_s16(vld1q_s16(lane), vdupq_n_s16(int16_t(at)));
    return vandq_u16(vcgeq_s16(p, vdupq_n_s16(int16_t(g.from[row]))), vcltq_s16(p, vdupq_n_s16(int16_t(g.to[row]))));
}

// Whether all rows see all positions of a panel.
struct Clear {
    int from, to;
    explicit Clear(const Sight& g) : from(*std::max_element(g.from, g.from + R)), to(*std::min_element(g.to, g.to + R)) {}
    bool operator()(int panel) const { return panel * R >= from && (panel + 1) * R <= to; }
};

inline float16_t* half(int16_t* p) { return reinterpret_cast<float16_t*>(p); }

// Four numbers, four times.
inline int8x16_t four(const uint8_t* p) { return vreinterpretq_s8_s32(vld1q_dup_s32(reinterpret_cast<const int32_t*>(p))); }
} // namespace

void soft_match(const uint8_t* xp, size_t k, const int8_t* w, size_t panels, int less, int16_t* o) {
    const int32x4_t by = vdupq_n_s32(-less);
    for (; panels; panels--, w += k * R, o += R * R)
        for (int r = 0; r < R / 2; r++) {
            int32x4_t high[8], low[8];
            for (int j = 0; j < 8; j++) high[j] = low[j] = vdupq_n_s32(0);
            const uint8_t* q = xp + 8 * r;
            const int8_t* v = w;
#pragma GCC unroll 4
            for (size_t g = 0; g < k / 4; g++, q += 4 * R, v += 4 * R) {
                const int8x16_t a = four(q), b = four(q + 4);
#pragma GCC unroll 8
                for (int j = 0; j < 8; j++) {
                    const int8x16_t c = vld1q_s8(v + 16 * j);
                    high[j] = vdotq_s32(high[j], c, a);
                    low[j] = vdotq_s32(low[j], c, b);
                }
            }
            const auto both = [&](int j) { return vmovn_s32(vrshlq_s32(vaddq_s32(vshlq_n_s32(high[j], 7), low[j]), by)); };
            for (int j = 0; j < 8; j += 2) vst1q_s16(o + r * R + 4 * j, vcombine_s16(both(j), both(j + 1)));
        }
}

// The weights minus 128 have a sign, and the values themselves are added 128 times.
void soft_blend(const uint8_t* xp, const int8_t* w, const uint16_t* panel, size_t pieces, int32_t* o) {
    int32x4_t all[8];
    for (auto& v : all) v = vdupq_n_s32(0);
    for (size_t i = 0; i < pieces; i++)
        for (int g = 0; g < 8; g++)
            for (int j = 0; j < 8; j++) all[j] = vdotq_s32(all[j], vld1q_s8(w + size_t(panel[i]) * R * R + 4 * R * g + 16 * j), vdupq_n_s8(64));
    for (int r = 0; r < R; r += 2) {
        int32x4_t a[8], b[8];
        for (int j = 0; j < 8; j++) a[j] = b[j] = vaddq_s32(all[j], all[j]);
        for (size_t i = 0; i < pieces; i++) {
            const uint8_t* q = xp + i * R * R + 4 * r;
            const int8_t* v = w + size_t(panel[i]) * R * R;
#pragma GCC unroll 8
            for (int g = 0; g < 8; g++, q += 4 * R, v += 4 * R) {
                const int8x16_t x = veorq_s8(four(q), vdupq_n_s8(-128)), y = veorq_s8(four(q + 4), vdupq_n_s8(-128));
#pragma GCC unroll 8
                for (int j = 0; j < 8; j++) {
                    const int8x16_t c = vld1q_s8(v + 16 * j);
                    a[j] = vdotq_s32(a[j], c, x);
                    b[j] = vdotq_s32(b[j], c, y);
                }
            }
        }
        for (int j = 0; j < 8; j++) {
            vst1q_s32(o + r * R + 4 * j, a[j]);
            vst1q_s32(o + (r + 1) * R + 4 * j, b[j]);
        }
    }
}

void soft_scores(int16_t* s, const int16_t* scale, const Sight& g, int16_t* top) {
    const Clear clear(g);
    const int16x8_t none = vdupq_n_s16(-32768);
    int16x8_t most[R];
    for (auto& v : most) v = none;
    for (int p = 0; p < g.panels; p++, scale += R) {
        const int16x8x4_t k = vld1q_s16_x4(scale);
        const bool all = clear(p);
        for (int i = 0; i < R; i++, s += R) {
            int16x8x4_t v = vld1q_s16_x4(s);
#pragma GCC unroll 4
            for (int j = 0; j < 4; j++) v.val[j] = vqrdmulhq_s16(v.val[j], k.val[j]);
            vst1q_s16_x4(s, v);
            if (!all)
                for (int j = 0; j < 4; j++) v.val[j] = vbslq_s16(seen(g, i, p * R + 8 * j), v.val[j], none);
            most[i] = vmaxq_s16(most[i], vmaxq_s16(vmaxq_s16(v.val[0], v.val[1]), vmaxq_s16(v.val[2], v.val[3])));
        }
    }
    for (int i = 0; i < R; i++) top[i] = vmaxvq_s16(most[i]);
}

void soft_powers(int16_t* s, const float16_t* scale, const Sight& g, const int16_t* top, const float16_t* by, float* sum, float* peak) {
    const Clear clear(g);
    for (int i = 0; i < R; i++) {
        const int16x8_t t = vdupq_n_s16(top[i]);
        const H a = vdupq_n_f16(by[i]), up = vdupq_n_f16(12.f);
        H most = vdupq_n_f16(0);
        float32x4_t all = vdupq_n_f32(0);
        for (int p = 0; p < g.panels; p++) {
            float16_t* const o = half(s) + (p * R + i) * R;
            const int16x8x4_t in = vld1q_s16_x4(s + (p * R + i) * R);
            const float16x8x4_t k = vld1q_f16_x4(scale + p * R);
            float16x8x4_t v;
#pragma GCC unroll 4
            for (int j = 0; j < 4; j++) v.val[j] = lifted(vfmaq_f16(up, vcvtq_f16_s16(vqsubq_s16(in.val[j], t)), a));
            if (!clear(p))
                for (int j = 0; j < 4; j++) v.val[j] = vreinterpretq_f16_u16(vandq_u16(vreinterpretq_u16_f16(v.val[j]), seen(g, i, p * R + 8 * j)));
            const H u = vaddq_f16(vaddq_f16(v.val[0], v.val[1]), vaddq_f16(v.val[2], v.val[3]));
            all = vaddq_f32(all, vaddq_f32(vcvt_f32_f16(vget_low_f16(u)), vcvt_high_f32_f16(u)));
#pragma GCC unroll 4
            for (int j = 0; j < 4; j++) v.val[j] = vmulq_f16(v.val[j], k.val[j]);
            most = vmaxq_f16(most, vmaxq_f16(vmaxq_f16(v.val[0], v.val[1]), vmaxq_f16(v.val[2], v.val[3])));
            vst1q_f16_x4(o, v);
        }
        sum[i] = vaddvq_f32(all);
        peak[i] = vmaxvq_f16(most);
    }
}

namespace {
// Four rows of 32 positions: every four of these are neighbours, and 128 bytes are between them and the next ones.
inline void beside(const uint8x16_t (*v)[2], uint8_t* o) {
#pragma GCC unroll 2
    for (int j = 0; j < 2; j++, o += 512) {
        const uint32x4_t a = vreinterpretq_u32_u8(v[0][j]), b = vreinterpretq_u32_u8(v[1][j]), c = vreinterpretq_u32_u8(v[2][j]), d = vreinterpretq_u32_u8(v[3][j]);
        const uint64x2_t p = vreinterpretq_u64_u32(vzip1q_u32(a, b)), q = vreinterpretq_u64_u32(vzip2q_u32(a, b)),
                         u = vreinterpretq_u64_u32(vzip1q_u32(c, d)), w = vreinterpretq_u64_u32(vzip2q_u32(c, d));
        vst1q_u8(o, vreinterpretq_u8_u64(vzip1q_u64(p, u)));
        vst1q_u8(o + 128, vreinterpretq_u8_u64(vzip2q_u64(p, u)));
        vst1q_u8(o + 256, vreinterpretq_u8_u64(vzip1q_u64(q, w)));
        vst1q_u8(o + 384, vreinterpretq_u8_u64(vzip2q_u64(q, w)));
    }
}
} // namespace

void soft_digits(const int16_t* s, const float16_t* by, int panels, Digits& o) {
    // Every number between -.5 and .5 is near the mean of a few neighbours: i/32 with the bits of i in the other order.
    static const struct Step {
        float16_t v[R];
        Step() {
            for (int i = 0; i < R; i++) {
                int turned = 0;
                for (int b = 0; b < 5; b++) turned |= (i >> b & 1) << (4 - b);
                v[i] = float16_t((float(turned) - 15.5f) / 32.f);
            }
        }
    } step;
    const float16x8x4_t more = vld1q_f16_x4(step.v);
    o.count = 0;
    std::fill_n(o.highs, R, 0);
    for (int p = 0; p < panels; p++) {
        uint8_t* const l = o.low + o.count * R * R;
        uint8x16_t any = vdupq_n_u8(0);
        for (int i = 0; i < R; i += 4) {
            uint8x16_t low[4][2];
#pragma GCC unroll 4
            for (int r = 0; r < 4; r++) {
                const H k = vdupq_n_f16(by[i + r]);
                const float16x8x4_t in = vld1q_f16_x4(reinterpret_cast<const float16_t*>(s) + (p * R + i + r) * R);
                uint16x8_t v[4];
#pragma GCC unroll 4
                for (int j = 0; j < 4; j++) v[j] = vreinterpretq_u16_s16(vcvtnq_s16_f16(vfmaq_f16(more.val[j], in.val[j], k)));
                low[r][0] = vuzp1q_u8(vreinterpretq_u8_u16(v[0]), vreinterpretq_u8_u16(v[1]));
                low[r][1] = vuzp1q_u8(vreinterpretq_u8_u16(v[2]), vreinterpretq_u8_u16(v[3]));
                any = vorrq_u8(any, vorrq_u8(low[r][0], low[r][1]));
                const uint16x8_t top = vmaxq_u16(vmaxq_u16(v[0], v[1]), vmaxq_u16(v[2], v[3]));
                if (vmaxvq_u16(top) < 256) continue;
                int32_t digits[8];
                for (int j = 0; j < 2; j++) vst1q_u8(reinterpret_cast<uint8_t*>(digits + 4 * j), vuzp2q_u8(vreinterpretq_u8_u16(v[2 * j]), vreinterpretq_u8_u16(v[2 * j + 1])));
                Digits::High* const to = o.high + size_t(i + r) * size_t(8 * panels);
                int& n = o.highs[i + r];
                for (int g = 0; g < 8; g++) {
                    to[n] = {digits[g], p * 8 + g};
                    n += digits[g] != 0;
                    any = vorrq_u8(any, vdupq_n_u8(1));
                }
            }
            beside(low, l + 4 * i);
        }
        if (vmaxvq_u8(any)) o.panel[o.count++] = uint16_t(p);
    }
}

void soft_highs(const Digits::High* high, int count, const int8_t* values, float* o, float by) {
    int32x4_t sum[8];
    for (auto& v : sum) v = vdupq_n_s32(0);
    for (int i = 0; i < count; i++) {
        const int8x16_t w = vreinterpretq_s8_s32(vdupq_n_s32(high[i].digits));
        const int8_t* const v = values + size_t(high[i].group) * 4 * R;
#pragma GCC unroll 8
        for (int j = 0; j < 8; j++) sum[j] = vdotq_s32(sum[j], vld1q_s8(v + 16 * j), w);
    }
    for (int j = 0; j < 8; j++) vst1q_f32(o + 4 * j, vfmaq_n_f32(vld1q_f32(o + 4 * j), vcvtq_f32_s32(sum[j]), 256.f * by));
}
} // namespace zd
#endif
