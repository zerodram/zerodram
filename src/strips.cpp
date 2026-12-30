#include "foreign.hpp"
#include "zerodram.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <vector>

namespace zd {
namespace {
using namespace foreign;

template <class T> void read(const uint8_t* p, size_t k, float* w) {
    for (size_t at = 0; at < k; at += GROUP, p += GROUP / T::COUNT * T::BYTES) {
        const int n = int(std::min(GROUP, k - at) / 32);
        float by[8 * T::PARTS], add[8 * T::PARTS] = {};
        T::open(p, n, by, add);
        for (int j = 0; j < n; j++, w += 32) {
            const Y v = T::values(p, j);
            int8_t q[32];
            vst1q_s8(q, first(v)), vst1q_s8(q + 16, second(v));
            for (int i = 0; i < 32; i++) {
                const int part = j * T::PARTS + (T::PARTS > 1 ? i / 16 : 0);
                w[i] = by[part] * float(q[i]) + add[part];
            }
        }
    }
}

template <class T> void product(const uint8_t* p, size_t k, const Fed* in, int rows, float* y) {
#if defined(__aarch64__)
    dot<T>(p, k, in, rows, y);
#else
    static const Product best = products()[All::number<T>()];
    best(p, k, in, rows, y);
#endif
}

// A weight is by*q + add. With 16 bits: z = q times a power of two, or if something is added, (by*q + add) / (its largest size) * 2^14, and the number is
// z * f / 2^15, where f = factor * size / unit is a product with 16 bits, too. Many of these numbers of so few bits lie exactly between two whole ones,
// and the instruction rounds all of them up. Together that would be an error of the whole sum, so every other z is smaller by one: these go down.
template <class T> float whole(const uint8_t* p, size_t k, const Sizes& size, int8_t* low, int8_t* high, uint32_t* mark, int32_t* total) {
    constexpr int P = T::PARTS, BITS = 8 * T::BYTES / T::COUNT, LARGEST = 127 * 128;
    constexpr int UP = [] { int n = 0; while (T::MOST << (n + 1) < 1 << 15) n++; return n; }(); // 8 or more
    constexpr float FINE = BITS > 7 ? 80 : BITS > 5 ? 40 : 20, REACH = T::ADDS ? float(T::MOST) / 2 : float(T::MOST), USUAL = .4f * REACH;
    constexpr size_t PARTS = 1024;
    alignas(16) float by[PARTS + 16], add[PARTS + 16];
    alignas(16) int16_t factor[PARTS + 16], times[PARTS + 16], plus[PARTS + 16];
    const size_t step = GROUP / T::COUNT * T::BYTES, parts = k / 32 * P;
    std::fill_n(by + parts / 16 * 16, 16, 0.f);
    if (T::ADDS) std::fill_n(add + parts / 16 * 16, 16, 0.f);
    for (size_t at = 0; at < k; at += GROUP) T::open(p + at / GROUP * step, int(std::min(GROUP, k - at) / 32), by + at / 32 * P, add + at / 32 * P);
    const float *top = size.top[P - 1].data(), *mean = size.mean[P - 1].data();
    // What is in the middle between the smallest and the largest number, and how far these are from zero.
    const auto middle = [&](size_t j) { return T::ADDS ? vabsq_f32(vfmaq_f32(vld1q_f32(add + j), vld1q_f32(by + j), vdupq_n_f32(REACH))) : vdupq_n_f32(0); };
    const auto reach = [&](size_t j) { return vfmaq_f32(middle(j), vabsq_f32(vld1q_f32(by + j)), vdupq_n_f32(REACH)); };
    F sum = vdupq_n_f32(0), most = sum;
    for (size_t j = 0; j < parts; j += 4) {
        const F m = middle(j), b = vabsq_f32(vld1q_f32(by + j));
        sum = vfmaq_f32(sum, vfmaq_f32(m, b, vdupq_n_f32(USUAL)), vld1q_f32(mean + j));
        most = vmaxq_f32(most, vmulq_f32(vfmaq_f32(m, b, vdupq_n_f32(REACH)), vld1q_f32(top + j)));
    }
    const float unit = std::max(vaddvq_f32(sum) / (float(parts) * FINE), vmaxvq_f32(most) / float(LARGEST));
    const float per = unit > 1e-30f && unit < 1e30f ? 1 / unit : 0; // zeros, or no numbers: then the results are none, either
    const auto put = [](int16_t* o, F a, F b) { vst1q_s16(o, vcombine_s16(vqmovn_s32(vcvtnq_s32_f32(a)), vqmovn_s32(vcvtnq_s32_f32(b)))); };
    for (size_t j = 0; j < parts; j += 8) {
        const auto scaled = [&](size_t i) { return vmulq_n_f32(vmulq_f32(T::ADDS ? reach(i) : vld1q_f32(by + i), vld1q_f32(top + i)), per * (T::ADDS ? 2.f : float(1 << (15 - UP)))); };
        put(factor + j, scaled(j), scaled(j + 4));
        if (!T::ADDS) continue;
        const auto share = [&](const float* v, size_t i) { return vdivq_f32(vmulq_n_f32(vld1q_f32(v + i), 1 << 14), vmaxq_f32(reach(i), vdupq_n_f32(1e-36f))); };
        put(times + j, share(by, j), share(by, j + 4));
        put(plus + j, share(add, j), share(add, j + 4));
    }
    const int16_t* part = size.part.data();
    const int8x16_t one = vdupq_n_s8(1);
    alignas(16) static constexpr int8_t EVEN[2][2][16] = {{{0, -1, 0, -1, 0, -1, 0, -1, 0, -1, 0, -1, 0, -1, 0, -1}, {0, -1, 0, -1, 0, -1, 0, -1, 0, -1, 0, -1, 0, -1, 0, -1}},
                                                          {{0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1}, {}}}; // the low bytes, and what is added to the high ones, for f < 0, too
    int32x4_t all = vdupq_n_s32(0);
    int32x4_t rest = vdupq_n_s32(0); // the high digits
    for (size_t at = 0; at < k; at += 32, part += 32) {
        const size_t j = at / 32 * P;
        const Y both = T::values(p + at / GROUP * step, int(at % GROUP / 32));
        const int8x16_t q[2] = {first(both), second(both)};
        int16x8_t v[4];
        UNROLL for (size_t h = 0; h < 2; h++) {
            const size_t i = j + h * (P - 1);
            int16x8_t a, b;
            if constexpr (T::ADDS) {
                const int16x8_t z = vdupq_n_s16(plus[i]), y = vdupq_n_s16(times[i]);
                a = vmlaq_s16(z, vmovl_s8(vget_low_s8(q[h])), y), b = vmlaq_s16(z, vmovl_high_s8(q[h]), y);
            } else {
                const auto& even = EVEN[factor[i] < 0];
                const int8x16_t y = vld1q_s8(even[0]), z = vqaddq_s8(vshlq_n_s8(q[h], UP - 8), vld1q_s8(even[1])); // -128 stays
                a = vreinterpretq_s16_s8(vzip1q_s8(y, z)), b = vreinterpretq_s16_s8(vzip2q_s8(y, z));
            }
            const int16x8_t f = vdupq_n_s16(factor[i]);
            v[2 * h] = vqrdmulhq_s16(a, vqrdmulhq_s16(vld1q_s16(part + 16 * h), f));
            v[2 * h + 1] = vqrdmulhq_s16(b, vqrdmulhq_s16(vld1q_s16(part + 16 * h + 8), f));
        }
        const uint16x8_t large = vorrq_u16(vorrq_u16(vreinterpretq_u16_s16(vabsq_s16(v[0])), vreinterpretq_u16_s16(vabsq_s16(v[1]))),
                                           vorrq_u16(vreinterpretq_u16_s16(vabsq_s16(v[2])), vreinterpretq_u16_s16(vabsq_s16(v[3]))));
        if (vmaxvq_u16(large) > 127) {
            UNROLL for (size_t h = 0; h < 4; h++) {
                const int16x8_t n = vmaxq_s16(vminq_s16(v[h], vdupq_n_s16(LARGEST)), vdupq_n_s16(-LARGEST)),
                                up = vreinterpretq_s16_u16(vandq_u16(vreinterpretq_u16_s16(vrshrq_n_s16(n, 7)), vcgtq_s16(vabsq_s16(n), vdupq_n_s16(127))));
                const int8x8_t digits = vmovn_s16(up);
                v[h] = vsubq_s16(n, vshlq_n_s16(up, 7));
                rest = vaddq_s32(rest, vaddq_s32(vmovl_s16(vget_low_s16(up)), vmovl_high_s16(up)));
                vst1_s8(high + at + 8 * h, digits);
                uint32_t* const o = mark + (at + 8 * h) / 4;
                vst1_u32(o, vorr_u32(vld1_u32(o), vreinterpret_u32_s8(digits)));
            }
        }
        const int8x16_t a = vuzp1q_s8(vreinterpretq_s8_s16(v[0]), vreinterpretq_s8_s16(v[1])), b = vuzp1q_s8(vreinterpretq_s8_s16(v[2]), vreinterpretq_s8_s16(v[3]));
        vst1q_s8(low + at, a), vst1q_s8(low + at + 16, b);
        all = vdotq_s32(vdotq_s32(all, a, one), b, one);
    }
    *total = vaddvq_s32(all) + 128 * vaddvq_s32(rest);
    return unit;
}

template <class T> constexpr Blocks kind(const char* name, int type) { return {name, type, T::COUNT, T::BYTES, read<T>, product<T>, whole<T>}; }

const Blocks KINDS[] = {
    {"F32", 0, 1, 4, [](const uint8_t* p, size_t k, float* w) { std::memcpy(w, p, 4 * k); }, nullptr, nullptr},
    {"F16", 1, 1, 2, [](const uint8_t* p, size_t k, float* w) { for (size_t i = 0; i < k; i++) w[i] = half(p + 2 * i); }, nullptr, nullptr},
    kind<Q40>("Q4_0", 2),
    kind<Q41>("Q4_1", 3),
    kind<Q50>("Q5_0", 6),
    kind<Q51>("Q5_1", 7),
    kind<Q80>("Q8_0", 8),
    kind<Q2K>("Q2_K", 10),
    kind<Q3K>("Q3_K", 11),
    kind<Q4K>("Q4_K", 12),
    kind<Q5K>("Q5_K", 13),
    kind<Q6K>("Q6_K", 14),
    kind<IQ4NL>("IQ4_NL", 20),
    kind<IQ4XS>("IQ4_XS", 23),
    {"BF16", 30, 1, 2,
     [](const uint8_t* p, size_t k, float* w) { for (size_t i = 0; i < k; i++) w[i] = __builtin_bit_cast(float, uint32_t(p[2 * i] | p[2 * i + 1] << 8) << 16); }, nullptr, nullptr},
    kind<MXFP4>("MXFP4", 39),
};
} // namespace

const Blocks* blocks(uint32_t type) {
    for (const Blocks& b : KINDS)
        if (uint32_t(b.type) == type) return &b;
    return nullptr;
}

void feed(const float* x, size_t k, uint8_t* out) {
    int8_t* q = reinterpret_cast<int8_t*>(out);
    float *unit = reinterpret_cast<float*>(out + 2 * k), *sum = unit + k / 32, *half = sum + k / 32;
    int32_t *total = reinterpret_cast<int32_t*>(half + k / 16), *part = total + k / 32;
    for (size_t i = 0; i < k; i += 32, x += 32, q += 64) {
        F v[8], most = vdupq_n_f32(0);
        UNROLL for (int j = 0; j < 8; j++) v[j] = vld1q_f32(x + 4 * j), most = vmaxq_f32(most, vabsq_f32(v[j]));
        const float top = vmaxvq_f32(most), one = top > 1e-30f ? top / Fed::MOST : 0, by = top > 1e-30f ? Fed::MOST / top : 0;
        int32_t s[2];
        UNROLL for (int j = 0; j < 2; j++) {
            int16x8_t c[2], h[2];
            UNROLL for (int t = 0; t < 2; t++) {
                const F* const u = v + 4 * j + 2 * t;
                c[t] = vuzp1q_s16(vreinterpretq_s16_s32(vcvtnq_s32_f32(vmulq_n_f32(u[0], by))), vreinterpretq_s16_s32(vcvtnq_s32_f32(vmulq_n_f32(u[1], by))));
                h[t] = vrshrq_n_s16(c[t], 7);
                c[t] = vsubq_s16(c[t], vshlq_n_s16(h[t], 7));
            }
            const int8x16_t a = vuzp1q_s8(vreinterpretq_s8_s16(h[0]), vreinterpretq_s8_s16(h[1])), b = vuzp1q_s8(vreinterpretq_s8_s16(c[0]), vreinterpretq_s8_s16(c[1]));
            vst1q_s8(q + 16 * j, a), vst1q_s8(q + 32 + 16 * j, b);
            const auto add = [](int8x16_t n) { return vaddvq_s32(vdotq_s32(vdupq_n_s32(0), n, vdupq_n_s8(1))); };
            s[j] = 128 * add(a) + add(b);
        }
        *unit++ = one, *sum++ = float(s[0] + s[1]) * one, *half++ = float(s[0]) * one, *half++ = float(s[1]) * one;
        *total++ = s[0] + s[1], *part++ = s[0], *part++ = s[1];
    }
}

float Fed::left(const float* from, size_t k) const {
    F all = vdupq_n_f32(0);
    for (size_t i = 0; i < k; i += 32)
        for (size_t j = 0; j < 32; j += 16) {
            const int8x16_t high = vld1q_s8(x + 2 * i + j), low = vld1q_s8(x + 2 * i + 32 + j);
            const int16x8_t v[] = {vmlaq_n_s16(vmovl_s8(vget_low_s8(low)), vmovl_s8(vget_low_s8(high)), 128), vmlaq_n_s16(vmovl_high_s8(low), vmovl_high_s8(high), 128)};
            for (size_t t = 0; t < 4; t++) {
                const F there = vcvtq_f32_s32(t % 2 ? vmovl_high_s16(v[t / 2]) : vmovl_s16(vget_low_s16(v[t / 2]))),
                        d = vfmsq_n_f32(vld1q_f32(from + i + j + 4 * t), there, unit[i / 32]);
                all = vfmaq_f32(all, d, d);
            }
        }
    return std::sqrt(vaddvq_f32(all)) * 1.001f;
}

void Sizes::start(size_t inputs, size_t threads) {
    k = inputs;
    seen.assign(threads * k, 0.f);
}

void Sizes::look(size_t thread, const float* x, int rows, size_t stride) {
    float* const s = seen.data() + thread * k;
    for (int r = 0; r < rows; r++, x += stride)
        for (size_t i = 0; i < k; i += 4) vst1q_f32(s + i, vmaxq_f32(vld1q_f32(s + i), vabsq_f32(vld1q_f32(x + i))));
}

void Sizes::end() {
    float* const s = seen.data();
    for (size_t t = k; t < seen.size(); t += k)
        for (size_t i = 0; i < k; i += 4) vst1q_f32(s + i, vmaxq_f32(vld1q_f32(s + i), vld1q_f32(s + t + i)));
    part.resize(k), less.resize(k);
    for (size_t h = 0; h < 2; h++) top[h].assign((k / 32 << h) + 8, 0.f), mean[h].assign((k / 32 << h) + 8, 0.f);
    for (size_t j = 0; j < k / 32; j++) {
        float* const v = s + 32 * j;
        float most = 0, sum = 0;
        for (size_t i = 0; i < 32; i++) {
            if (!(v[i] >= 1e-20f && v[i] < 1e30f)) v[i] = 1; // a product with zeros, or a model that calculates nonsense
            less[32 * j + i] = 1 / v[i];
            most = std::max(most, v[i]);
            sum += v[i];
        }
        for (size_t i = 0; i < 32; i++) part[32 * j + i] = int16_t(std::nearbyintf(v[i] / most * 32767));
        for (size_t h = 0; h < 2; h++) std::fill_n(top[h].data() + (j << h), 1 << h, most), std::fill_n(mean[h].data() + (j << h), 1 << h, sum / 32);
    }
}

Quant Sizes::code(const float* x, uint8_t* out) const {
    F lo = vdupq_n_f32(0), hi = lo;
    for (size_t i = 0; i < k; i += 4) {
        const F v = vmulq_f32(vld1q_f32(x + i), vld1q_f32(less.data() + i));
        lo = vminq_f32(lo, v);
        hi = vmaxq_f32(hi, v);
    }
    const Quant q = quant({vminvq_f32(lo), vmaxvq_f32(hi)});
    const F s = vdupq_n_f32(1.f / q.scale);
    const int16x8_t z = vdupq_n_s16(int16_t(q.zero));
    const auto four = [&](size_t i) { return vreinterpretq_s16_s32(vcvtnq_s32_f32(vmulq_f32(vmulq_f32(vld1q_f32(x + i), vld1q_f32(less.data() + i)), s))); };
    const auto eight = [&](size_t i) { return vaddq_s16(vuzp1q_s16(four(i), four(i + 4)), z); };
    for (size_t i = 0; i < k; i += 16) vst1q_u8(out + i, vqmovun_high_s16(vqmovun_s16(eight(i)), eight(i + 8)));
    return q;
}
} // namespace zd

int64_t zd_strip(uint32_t type, const uint8_t* strip, int64_t k, const float* x, int rows, float* out) {
    const zd::Blocks* b = zd::blocks(type);
    if (!b || k <= 0 || k % 32 || k % b->count || rows < -1 || rows > zd::Blocks::ROWS || (rows && !b->dot) || k > 1 << 14) return 0;
    if (out && !rows) b->read(strip, size_t(k), out);
    if (out && rows < 0) {
        zd::Sizes size;
        size.start(size_t(k), 1);
        size.look(0, x, 1, 0);
        size.end();
        std::vector<int8_t> low(size_t(k), 0), high(size_t(k), 0);
        std::vector<uint32_t> mark(size_t(k / 4), 0);
        int32_t sum = 0;
        const float unit = b->whole(strip, size_t(k), size, low.data(), high.data(), mark.data(), &sum);
        for (size_t i = 0; i < size_t(k); i++) {
            const int n = low[i] + 128 * high[i];
            out[i] = unit * float(n);
            sum -= n;
            if (high[i] && !mark[i / 4]) return -1;
        }
        if (sum) return -1;
    }
    if (out && rows > 0) {
        const size_t size = zd::Fed::bytes(size_t(k));
        std::vector<uint8_t> room(size * size_t(rows));
        zd::Fed in[zd::Blocks::ROWS];
        for (int r = 0; r < rows; r++) {
            zd::feed(x + r * k, size_t(k), room.data() + size_t(r) * size);
            in[r] = zd::Fed(room.data() + size_t(r) * size, size_t(k));
        }
        b->dot(strip, size_t(k), in, rows, out);
    }
    return int64_t(b->strip(size_t(k)));
}
