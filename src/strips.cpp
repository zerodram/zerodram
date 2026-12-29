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

// Every kind of blocks says how many weights and bytes a block has, how many factors there are for 32 weights, and whether something is added to
// them. open: the factors of up to 256 weights, and what is added. values: the whole numbers number 32j to 32j+31 of these weights.
struct Q80 { // eight bits
    static constexpr int COUNT = 32, BYTES = 34, PARTS = 1;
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
    static constexpr int COUNT = 32, BYTES = 18, PARTS = 1;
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
    static constexpr int COUNT = 32, BYTES = 20, PARTS = 1;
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
    static constexpr int COUNT = 32, BYTES = 22, PARTS = 1;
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
    static constexpr int COUNT = 32, BYTES = 24, PARTS = 1;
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
    static constexpr int COUNT = 32, BYTES = 17, PARTS = 1;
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
    static constexpr int COUNT = 32, BYTES = 18, PARTS = 1;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int n, float* by, float*) {
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) { look_up<IQ4NL>(p + BYTES * j, UNEVEN, a, b); }
};

struct IQ4XS { // factor, two bits and four bits of eight smaller ones, numbers
    static constexpr int COUNT = 256, BYTES = 136, PARTS = 1;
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
    static constexpr int COUNT = 256, BYTES = 144, PARTS = 1;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int, float* by, float* add) { sixes(p + 4, half(p), half(p + 2), by, add); }
    static void values(const uint8_t* p, int j, int8x16_t& a, int8x16_t& b) {
        p += 16 + 32 * (j / 2);
        const B x = vld1q_u8(p), y = vld1q_u8(p + 16);
        a = whole(j % 2 ? high(x) : low(x)), b = whole(j % 2 ? high(y) : low(y));
    }
};

struct Q5K { // the same with the fifth bits before the numbers: bit j of 32 bytes
    static constexpr int COUNT = 256, BYTES = 176, PARTS = 1;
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
    static constexpr int COUNT = 256, BYTES = 210, PARTS = 2;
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
    static constexpr int COUNT = 256, BYTES = 110, PARTS = 2;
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
    static constexpr int COUNT = 256, BYTES = 84, PARTS = 2;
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
                const int8_t* x = in[r].x + at + size_t(j) * 32;
                const auto zero = vdupq_n_s32(0);
                if constexpr (P == 1) {
                    int32x4_t d[4] = {zero, zero, zero, zero};
                    UNROLL for (int t = 0; t < C; t++) d[t] = vdotq_s32(dot(v[2 * t], x + 32 * t), v[2 * t + 1], vld1q_s8(x + 32 * t + 16));
                    sum[r] = vfmaq_f32(sum[r], vcvtq_f32_s32(vpaddq_s32(vpaddq_s32(d[0], d[1]), vpaddq_s32(d[2], d[3]))), factor[r][j / 4]);
                } else {
                    const auto two = [&](int t) __attribute__((always_inline)) {
                        return vcvtq_f32_s32(vpaddq_s32(vpaddq_s32(dot(v[2 * t], x + 32 * t), dot(v[2 * t + 1], x + 32 * t + 16)),
                                                        vpaddq_s32(dot(v[2 * t + 2], x + 32 * t + 32), dot(v[2 * t + 3], x + 32 * t + 48))));
                    };
                    sum[r] = vfmaq_f32(vfmaq_f32(sum[r], two(0), factor[r][j / 2]), two(2), factor[r][j / 2 + 1]);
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

template <class T> constexpr Blocks kind(const char* name, int type) { return {name, type, T::COUNT, T::BYTES, read<T>, dot<T>}; }

const Blocks KINDS[] = {
    {"F32", 0, 1, 4, [](const uint8_t* p, size_t k, float* w) { std::memcpy(w, p, 4 * k); }, nullptr},
    {"F16", 1, 1, 2, [](const uint8_t* p, size_t k, float* w) { for (size_t i = 0; i < k; i++) w[i] = half(p + 2 * i); }, nullptr},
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
     [](const uint8_t* p, size_t k, float* w) { for (size_t i = 0; i < k; i++) w[i] = __builtin_bit_cast(float, uint32_t(p[2 * i] | p[2 * i + 1] << 8) << 16); }, nullptr},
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
    float *unit = reinterpret_cast<float*>(out + k), *sum = unit + k / 32, *half = sum + k / 32;
    for (size_t i = 0; i < k; i += 32, x += 32, q += 32) {
        F v[8], most = vdupq_n_f32(0);
        UNROLL for (int j = 0; j < 8; j++) v[j] = vld1q_f32(x + 4 * j), most = vmaxq_f32(most, vabsq_f32(v[j]));
        const float top = vmaxvq_f32(most), one = top > 1e-30f ? top / 127 : 0, by = top > 1e-30f ? 127 / top : 0;
        int16x8_t h[4];
        UNROLL for (int j = 0; j < 4; j++)
            h[j] = vuzp1q_s16(vreinterpretq_s16_s32(vcvtnq_s32_f32(vmulq_n_f32(v[2 * j], by))), vreinterpretq_s16_s32(vcvtnq_s32_f32(vmulq_n_f32(v[2 * j + 1], by))));
        const int8x16_t a = vuzp1q_s8(vreinterpretq_s8_s16(h[0]), vreinterpretq_s8_s16(h[1])), b = vuzp1q_s8(vreinterpretq_s8_s16(h[2]), vreinterpretq_s8_s16(h[3]));
        vst1q_s8(q, a), vst1q_s8(q + 16, b);
        const auto total = [](int8x16_t c) { return vaddvq_s32(vdotq_s32(vdupq_n_s32(0), c, vdupq_n_s8(1))); };
        const int32_t s = total(a), t = total(b);
        *unit++ = one, *sum++ = float(s + t) * one, *half++ = float(s) * one, *half++ = float(t) * one;
    }
}
} // namespace zd

int64_t zd_strip(uint32_t type, const uint8_t* strip, int64_t k, const float* x, int rows, float* out) {
    const zd::Blocks* b = zd::blocks(type);
    if (!b || k <= 0 || k % 32 || k % b->count || rows < 0 || rows > zd::Blocks::ROWS || (rows && !b->dot)) return 0;
    if (out && !rows) b->read(strip, size_t(k), out);
    if (out && rows) {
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
