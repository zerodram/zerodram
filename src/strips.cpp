#include "strips.hpp"
#include "port.hpp"
#include "zerodram.h"
#include "unroll.hpp"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <vector>

namespace zd {
namespace {
using F = float32x4_t;
using B = uint8x16_t;
constexpr size_t GROUP = 256; // so many weights at a time: a block of 256 or eight of 32

float half(const uint8_t* p) {
    float16_t v;
    std::memcpy(&v, p, 2);
    return float(v);
}
uint32_t word(const uint8_t* p) {
    uint32_t v;
    std::memcpy(&v, p, 4);
    return v;
}

// Eight numbers of one byte each, times `by`.
void eight(uint32_t low, uint32_t high, float by, float* out) {
    const uint32_t both[2] = {low, high};
    const auto h = vmovl_u8(vld1_u8(reinterpret_cast<const uint8_t*>(both)));
    vst1q_f32(out, vmulq_f32(vcvtq_f32_u32(vmovl_u16(vget_low_u16(h))), vdupq_n_f32(by)));
    vst1q_f32(out + 4, vmulq_f32(vcvtq_f32_u32(vmovl_high_u16(h)), vdupq_n_f32(by)));
}

B low(B v) { return vandq_u8(v, vdupq_n_u8(15)); }
B high(B v) { return vshrq_n_u8(v, 4); }
int8x16_t whole(B v) { return vreinterpretq_s8_u8(v); }
// 16 numbers for the bits of two bytes: 255 where a bit is set.
B spread(const uint8_t* p) {
    alignas(16) static constexpr uint8_t place[16] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1}, bit[16] = {1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128};
    alignas(16) uint8_t v[16] = {p[0], p[1]};
    return vtstq_u8(vqtbl1q_u8(vld1q_u8(v), vld1q_u8(place)), vld1q_u8(bit));
}

// Every kind of blocks says how many weights and bytes a block has, how many factors there are for 32 weights, the largest whole number, and whether
// something is added to them. open: the factors of up to 256 weights, and what is added. values: the whole numbers number 32j to 32j+31 of these weights.
struct Q80 { // eight bits
    static constexpr int COUNT = 32, BYTES = 34, PARTS = 1, MOST = 127;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int n, float* by, float*) {
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const int8_t* q = reinterpret_cast<const int8_t*>(p + BYTES * j + 2);
        a = vld1q_s8(q), b = vld1q_s8(q + 16);
    }
};

struct Q40 {
    static constexpr int COUNT = 32, BYTES = 18, PARTS = 1, MOST = 8;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int n, float* by, float*) {
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const B q = vld1q_u8(p + BYTES * j + 2), mid = vdupq_n_u8(8);
        a = whole(vsubq_u8(low(q), mid)), b = whole(vsubq_u8(high(q), mid));
    }
};

struct Q41 {
    static constexpr int COUNT = 32, BYTES = 20, PARTS = 1, MOST = 15;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int n, float* by, float* add) {
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j), add[j] = half(p + BYTES * j + 2);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const B q = vld1q_u8(p + BYTES * j + 4);
        a = whole(low(q)), b = whole(high(q));
    }
};

struct Q50 {
    static constexpr int COUNT = 32, BYTES = 22, PARTS = 1, MOST = 16;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int n, float* by, float*) {
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        p += BYTES * j + 2;
        const B q = vld1q_u8(p + 4), off = vdupq_n_u8(16); // 16 is taken away where the fifth bit is not set
        a = whole(vsubq_u8(low(q), vbicq_u8(off, spread(p)))), b = whole(vsubq_u8(high(q), vbicq_u8(off, spread(p + 2))));
    }
};

struct Q51 {
    static constexpr int COUNT = 32, BYTES = 24, PARTS = 1, MOST = 31;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int n, float* by, float* add) {
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j), add[j] = half(p + BYTES * j + 2);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        p += BYTES * j + 4;
        const B q = vld1q_u8(p + 4), on = vdupq_n_u8(16);
        a = whole(vorrq_u8(low(q), vandq_u8(on, spread(p)))), b = whole(vorrq_u8(high(q), vandq_u8(on, spread(p + 2))));
    }
};

// MXFP4: numbers with one bit after the first one, and a power of two for each 32 of them.
struct Powers {
    float v[256];
    constexpr Powers() : v() {
        for (uint32_t e = 0; e < 256; e++) v[e] = __builtin_bit_cast(float, e < 2 ? 0x00200000u << e : (e - 1) << 23);
    }
};
constexpr Powers POWERS;

template <class T> void look_up(const uint8_t* p, const int8_t* table, int8x16_t& a, int8x16_t& b) {
    const B q = vld1q_u8(p + T::BYTES - 16), t = vreinterpretq_u8_s8(vld1q_s8(table));
    a = whole(vqtbl1q_u8(t, low(q))), b = whole(vqtbl1q_u8(t, high(q)));
}

struct MXFP4 {
    static constexpr int COUNT = 32, BYTES = 17, PARTS = 1, MOST = 12;
    static constexpr bool ADDS = false;
    alignas(16) static constexpr int8_t TABLE[16] = {0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12};
    static void open(const uint8_t* p, int n, float* by, float*) {
        for (int j = 0; j < n; j++) by[j] = POWERS.v[p[BYTES * j]];
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) { look_up<MXFP4>(p + BYTES * j, TABLE, a, b); }
};

// Sixteen numbers that lie closer together near zero.
alignas(16) constexpr int8_t UNEVEN[16] = {-127, -104, -83, -65, -49, -35, -22, -10, 1, 13, 25, 38, 53, 69, 89, 113};

struct IQ4NL {
    static constexpr int COUNT = 32, BYTES = 18, PARTS = 1, MOST = 127;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int n, float* by, float*) {
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) { look_up<IQ4NL>(p + BYTES * j, UNEVEN, a, b); }
};

struct IQ4XS { // factor, two bits and four bits of eight smaller ones, numbers
    static constexpr int COUNT = 256, BYTES = 136, PARTS = 1, MOST = 127;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int, float* by, float*) {
        const float d = half(p);
        const uint32_t top = p[2] | uint32_t(p[3]) << 8;
        for (int j = 0; j < 8; j++) by[j] = d * float(int((p[4 + j / 2] >> 4 * (j % 2) & 15) | (top >> 2 * j & 3) << 4) - 32);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const B q = vld1q_u8(p + 8 + 16 * j), t = vreinterpretq_u8_s8(vld1q_s8(UNEVEN));
        a = whole(vqtbl1q_u8(t, low(q))), b = whole(vqtbl1q_u8(t, high(q)));
    }
};

// Eight factors and eight numbers to take away, each of six bits, in twelve bytes.
void sixes(const uint8_t* p, float d, float less, float* by, float* add) {
    const uint32_t a = word(p), b = word(p + 4), c = word(p + 8), six = 0x3f3f3f3f, four = 0x0f0f0f0f, two = 0x30303030;
    eight(a & six, (c & four) | (a >> 2 & two), d, by);
    eight(b & six, (c >> 4 & four) | (b >> 2 & two), -less, add);
}

struct Q4K { // two factors, sixes, numbers: 32 low halves of 32 bytes, then the high ones
    static constexpr int COUNT = 256, BYTES = 144, PARTS = 1, MOST = 15;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int, float* by, float* add) { sixes(p + 4, half(p), half(p + 2), by, add); }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        p += 16 + 32 * (j / 2);
        const B x = vld1q_u8(p), y = vld1q_u8(p + 16);
        a = whole(j % 2 ? high(x) : low(x)), b = whole(j % 2 ? high(y) : low(y));
    }
};

struct Q5K { // the same with the fifth bits before the numbers: bit j of 32 bytes
    static constexpr int COUNT = 256, BYTES = 176, PARTS = 1, MOST = 31;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int, float* by, float* add) { sixes(p + 4, half(p), half(p + 2), by, add); }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const B bit = vdupq_n_u8(uint8_t(1 << j)), on = vdupq_n_u8(16);
        const auto fifth = [&](int i) { return vandq_u8(vtstq_u8(vld1q_u8(p + 16 + i), bit), on); };
        const uint8_t* q = p + 48 + 32 * (j / 2);
        const B x = vld1q_u8(q), y = vld1q_u8(q + 16);
        a = whole(vorrq_u8(j % 2 ? high(x) : low(x), fifth(0))), b = whole(vorrq_u8(j % 2 ? high(y) : low(y), fifth(16)));
    }
};

// Two bits of 16 bytes, from bit 2i on.
B pair(const uint8_t* p, int i) {
    const B v = vld1q_u8(p), three = vdupq_n_u8(3);
    return vandq_u8(i == 0 ? v : i == 1 ? vshrq_n_u8(v, 2) : i == 2 ? vshrq_n_u8(v, 4) : vshrq_n_u8(v, 6), three);
}

struct Q6K { // numbers, 128 times four bits and then two bits, 16 factors, and the one of all
    static constexpr int COUNT = 256, BYTES = 210, PARTS = 2, MOST = 32;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int, float* by, float*) {
        const float d = half(p + 208);
        for (int i = 0; i < 16; i++) by[i] = d * float(int8_t(p[192 + i]));
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const uint8_t *q = p + 64 * (j / 4) + 32 * (j % 2), *t = p + 128 + 32 * (j / 4);
        const B x = vld1q_u8(q), y = vld1q_u8(q + 16), mid = vdupq_n_u8(32);
        const bool up = j % 4 > 1;
        a = whole(vsubq_u8(vorrq_u8(up ? high(x) : low(x), vshlq_n_u8(pair(t, j % 4), 4)), mid));
        b = whole(vsubq_u8(vorrq_u8(up ? high(y) : low(y), vshlq_n_u8(pair(t + 16, j % 4), 4)), mid));
    }
};

struct Q3K { // bit j of 32 bytes says that 4 is not taken away, then two bits of every number, 16 factors of six bits, and the one of all
    static constexpr int COUNT = 256, BYTES = 110, PARTS = 2, MOST = 4;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int, float* by, float*) {
        const float d = half(p + 108);
        const uint8_t* s = p + 96;
        for (int i = 0; i < 16; i++) by[i] = d * float(int((s[i % 8] >> (i < 8 ? 0 : 4) & 15) | (s[8 + i % 4] >> 2 * (i / 4) & 3) << 4) - 32);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const uint8_t* q = p + 32 + 32 * (j / 4);
        const B bit = vdupq_n_u8(uint8_t(1 << j)), four = vdupq_n_u8(4);
        a = whole(vsubq_u8(pair(q, j % 4), vbicq_u8(four, vtstq_u8(vld1q_u8(p), bit))));
        b = whole(vsubq_u8(pair(q + 16, j % 4), vbicq_u8(four, vtstq_u8(vld1q_u8(p + 16), bit))));
    }
};

struct Q2K { // 16 factors of four bits and 16 numbers to take away, numbers of two bits, and the factors of all
    static constexpr int COUNT = 256, BYTES = 84, PARTS = 2, MOST = 3;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int, float* by, float* add) {
        const float d = half(p + 80), less = half(p + 82);
        for (int i = 0; i < 16; i++) by[i] = d * float(p[i] & 15), add[i] = -less * float(p[i] >> 4);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        const uint8_t* q = p + 16 + 32 * (j / 4);
        a = whole(pair(q, j % 4)), b = whole(pair(q + 16, j % 4));
    }
};

template <class T> void read(const uint8_t* p, size_t k, float* w) {
    for (size_t at = 0; at < k; at += GROUP, p += GROUP / T::COUNT * T::BYTES) {
        const int n = int(std::min(GROUP, k - at) / 32);
        float by[8 * T::PARTS], add[8 * T::PARTS] = {};
        T::open(p, n, by, add);
        for (int j = 0; j < n; j++, w += 32) {
            int8x16_t v[2];
            T::values(p, j, v[0], v[1]);
            int8_t q[32];
            vst1q_s8(q, v[0]), vst1q_s8(q + 16, v[1]);
            for (int i = 0; i < 32; i++) {
                const int part = j * T::PARTS + (T::PARTS > 1 ? i / 16 : 0);
                w[i] = by[part] * float(q[i]) + add[part];
            }
        }
    }
}

// The sums of whole numbers over 16 or 32 weights are exact. As floating point numbers they are added in four lanes, in the order of the file, so the
// result is the same on every CPU, and for one row or several.
template <class T, int N> void dots(const uint8_t* p, size_t k, const Fed* in, float* y) {
    constexpr int P = T::PARTS;
    F sum[N];
    for (int r = 0; r < N; r++) sum[r] = vdupq_n_f32(0);
    const auto dot = [](int8x16_t a, const int8_t* x) __attribute__((always_inline)) { return vdotq_s32(vdupq_n_s32(0), a, vld1q_s8(x)); };
    for (size_t at = 0; at < k; at += GROUP, p += GROUP / T::COUNT * T::BYTES) {
        const int n = int(std::min(GROUP, k - at) / 32);
        alignas(16) float by[8 * P], add[8 * P];
        if (n < 8) std::memset(by, 0, sizeof by), std::memset(add, 0, sizeof add);
        T::open(p, n, by, add);
        F factor[N][2 * P];
        for (int r = 0; r < N; r++) {
            float last[8] = {}; // the units after the last ones
            const float* u = in[r].unit + at / 32;
            if (n < 8) std::copy(u, u + n, last), u = last;
            for (int h = 0; h < 2; h++) {
                const F v = vld1q_f32(u + 4 * h);
                if constexpr (P == 1) {
                    factor[r][h] = vmulq_f32(vld1q_f32(by + 4 * h), v);
                    if (T::ADDS) {
                        float some[4] = {};
                        const float* s = in[r].sum + at / 32 + 4 * h;
                        if (n < 8) std::copy(s, s + std::clamp(n - 4 * h, 0, 4), some), s = some;
                        sum[r] = vfmaq_f32(sum[r], vld1q_f32(add + 4 * h), vld1q_f32(s));
                    }
                } else {
                    const auto w = vreinterpretq_s32_f32(v);
                    factor[r][2 * h] = vmulq_f32(vld1q_f32(by + 8 * h), vreinterpretq_f32_s32(vzip1q_s32(w, w)));
                    factor[r][2 * h + 1] = vmulq_f32(vld1q_f32(by + 8 * h + 4), vreinterpretq_f32_s32(vzip2q_s32(w, w)));
                    if (T::ADDS) {
                        const float* s = in[r].half + at / 16 + 8 * h; // blocks of 256 only
                        sum[r] = vfmaq_f32(vfmaq_f32(sum[r], vld1q_f32(add + 8 * h), vld1q_f32(s)), vld1q_f32(add + 8 * h + 4), vld1q_f32(s + 4));
                    }
                }
            }
        }
        const auto four = [&](int j, auto count) __attribute__((always_inline)) {
            constexpr int C = decltype(count)::value;
            int8x16_t v[8];
            UNROLL for (int t = 0; t < C; t++) T::values(p, j + t, v[2 * t], v[2 * t + 1]);
            UNROLL for (int r = 0; r < N; r++) {
                const int8_t* x = in[r].x + 2 * (at + size_t(j) * 32);
                const auto join = [](int32x4_t h, int32x4_t l) __attribute__((always_inline)) { return vcvtq_f32_s32(vaddq_s32(vshlq_n_s32(h, 7), l)); };
                if constexpr (P == 1) {
                    const auto part = [&](const int8_t* y) __attribute__((always_inline)) {
                        const auto zero = vdupq_n_s32(0);
                        int32x4_t d[4] = {zero, zero, zero, zero};
                        UNROLL for (int t = 0; t < C; t++) d[t] = vdotq_s32(dot(v[2 * t], y + 64 * t), v[2 * t + 1], vld1q_s8(y + 64 * t + 16));
                        return vpaddq_s32(vpaddq_s32(d[0], d[1]), vpaddq_s32(d[2], d[3]));
                    };
                    sum[r] = vfmaq_f32(sum[r], join(part(x), part(x + 32)), factor[r][j / 4]);
                } else {
                    const auto two = [&](int t, const int8_t* y) __attribute__((always_inline)) {
                        return vpaddq_s32(vpaddq_s32(dot(v[2 * t], y + 64 * t), dot(v[2 * t + 1], y + 64 * t + 16)),
                                          vpaddq_s32(dot(v[2 * t + 2], y + 64 * t + 64), dot(v[2 * t + 3], y + 64 * t + 80)));
                    };
                    sum[r] = vfmaq_f32(vfmaq_f32(sum[r], join(two(0, x), two(0, x + 32)), factor[r][j / 2]), join(two(2, x), two(2, x + 32)), factor[r][j / 2 + 1]);
                }
            }
        };
        if (n == 8) [[likely]] {
            four(0, std::integral_constant<int, 4>());
            four(4, std::integral_constant<int, 4>());
        } else if constexpr (P == 1) {
            int j = 0;
            for (; j + 4 <= n; j += 4) four(j, std::integral_constant<int, 4>());
            if (n - j == 3) four(j, std::integral_constant<int, 3>());
            if (n - j == 2) four(j, std::integral_constant<int, 2>());
            if (n - j == 1) four(j, std::integral_constant<int, 1>());
        }
    }
    for (int r = 0; r < N; r++) y[r] = vaddvq_f32(sum[r]);
}

template <class T> void dot(const uint8_t* p, size_t k, const Fed* in, int rows, float* y) {
    switch (rows) {
    case 1: return dots<T, 1>(p, k, in, y);
    case 2: return dots<T, 2>(p, k, in, y);
    case 3: return dots<T, 3>(p, k, in, y);
    default: return dots<T, 4>(p, k, in, y);
    }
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
        int8x16_t q[2];
        T::values(p + at / GROUP * step, int(at % GROUP / 32), q[0], q[1]);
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

template <class T> constexpr Blocks kind(const char* name, int type) { return {name, type, T::COUNT, T::BYTES, read<T>, dot<T>, whole<T>}; }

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
            const auto total = [](int8x16_t n) { return vaddvq_s32(vdotq_s32(vdupq_n_s32(0), n, vdupq_n_s8(1))); };
            s[j] = 128 * total(a) + total(b);
        }
        *unit++ = one, *sum++ = float(s[0] + s[1]) * one, *half++ = float(s[0]) * one, *half++ = float(s[1]) * one;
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
