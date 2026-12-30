// The blocks of GGUF files: what a block of every kind holds, and the product of a strip with a few rows of inputs. Everything in here is private to the
// file that includes it, and it uses no functions of the library of C++ that a linker could share: on x86-64 this is compiled for every kind of processor,
// see avx.cpp.
#pragma once
#include "ahead.hpp"
#include "port.hpp"
#include "strips.hpp"
#include "unroll.hpp"
#include <cstring>
#include <type_traits>

namespace zd {
namespace {
namespace foreign {
using F = float32x4_t;
constexpr size_t GROUP = 256; // so many weights at a time: a block of 256 or eight of 32
constexpr size_t least(size_t a, size_t b) { return a < b ? a : b; }
#define INLINE inline __attribute__((always_inline))

// 32 bytes: two registers, or a wide one.
#if defined(__aarch64__)
struct Y {
    uint8x16_t a, b;
};
INLINE Y load(const uint8_t* p) { return {vld1q_u8(p), vld1q_u8(p + 16)}; }
INLINE Y all(int v) { return {vdupq_n_u8(uint8_t(v)), vdupq_n_u8(uint8_t(v))}; }
INLINE Y both(Y x, Y y) { return {vandq_u8(x.a, y.a), vandq_u8(x.b, y.b)}; }
INLINE Y either(Y x, Y y) { return {vorrq_u8(x.a, y.a), vorrq_u8(x.b, y.b)}; }
INLINE Y without(Y x, Y y) { return {vbicq_u8(x.a, y.a), vbicq_u8(x.b, y.b)}; } // the bits that y does not have
INLINE Y minus(Y x, Y y) { return {vsubq_u8(x.a, y.a), vsubq_u8(x.b, y.b)}; }
INLINE Y meet(Y x, Y y) { return {vtstq_u8(x.a, y.a), vtstq_u8(x.b, y.b)}; } // 255 where they have a bit in common
template <int N> INLINE Y right(Y x) { return {vshrq_n_u8(x.a, N), vshrq_n_u8(x.b, N)}; }
template <int N> INLINE Y left(Y x) { return {vshlq_n_u8(x.a, N), vshlq_n_u8(x.b, N)}; }
INLINE Y nibbles(const uint8_t* p) { // the low halves of 16 bytes, then the high ones
    const uint8x16_t v = vld1q_u8(p);
    return {vandq_u8(v, vdupq_n_u8(15)), vshrq_n_u8(v, 4)};
}
INLINE Y pick(const int8_t* table, Y i) {
    const uint8x16_t t = vreinterpretq_u8_s8(vld1q_s8(table));
    return {vqtbl1q_u8(t, i.a), vqtbl1q_u8(t, i.b)};
}
INLINE Y again(const uint8_t* p) { // four bytes, eight times
    uint32_t v;
    std::memcpy(&v, p, 4);
    const uint8x16_t x = vreinterpretq_u8_u32(vdupq_n_u32(v));
    return {x, x};
}
INLINE Y arrange(Y x, const uint8_t* places) { return {vqtbl1q_u8(x.a, vld1q_u8(places)), vqtbl1q_u8(x.b, vld1q_u8(places + 16))}; }
INLINE int8x16_t first(Y x) { return vreinterpretq_s8_u8(x.a); }
INLINE int8x16_t second(Y x) { return vreinterpretq_s8_u8(x.b); }
#else
using Y = __m256i;
INLINE Y load(const uint8_t* p) { return _mm256_loadu_si256(reinterpret_cast<const Y*>(p)); }
INLINE Y all(int v) { return _mm256_set1_epi8(char(v)); }
INLINE Y both(Y x, Y y) { return _mm256_and_si256(x, y); }
INLINE Y either(Y x, Y y) { return _mm256_or_si256(x, y); }
INLINE Y without(Y x, Y y) { return _mm256_andnot_si256(y, x); } // the bits that y does not have
INLINE Y minus(Y x, Y y) { return _mm256_sub_epi8(x, y); }
INLINE Y meet(Y x, Y y) { return _mm256_xor_si256(_mm256_cmpeq_epi8(_mm256_and_si256(x, y), _mm256_setzero_si256()), all(-1)); } // 255 where they have a bit in common
template <int N> INLINE Y right(Y x) { return both(_mm256_srli_epi16(x, N), all(255 >> N)); }
template <int N> INLINE Y left(Y x) { return both(_mm256_slli_epi16(x, N), all(255 << N & 255)); }
INLINE Y twice(const void* p) { return _mm256_broadcastsi128_si256(_mm_loadu_si128(static_cast<const __m128i*>(p))); }
INLINE Y nibbles(const uint8_t* p) { return both(_mm256_srlv_epi64(twice(p), _mm256_setr_epi64x(0, 0, 4, 4)), all(15)); } // the low halves of 16 bytes, then the high ones
INLINE Y pick(const int8_t* table, Y i) { return _mm256_shuffle_epi8(twice(table), i); }
INLINE Y again(const uint8_t* p) { // four bytes, eight times
    int32_t v;
    std::memcpy(&v, p, 4);
    return _mm256_set1_epi32(v);
}
INLINE Y arrange(Y x, const uint8_t* places) { return _mm256_shuffle_epi8(x, load(places)); }
INLINE int8x16_t first(Y x) { return _mm256_castsi256_si128(x); }
INLINE int8x16_t second(Y x) { return _mm256_extracti128_si256(x, 1); }
#endif
INLINE Y low(Y x) { return both(x, all(15)); }
INLINE Y two(Y x, int i) { return both(i == 0 ? x : i == 1 ? right<2>(x) : i == 2 ? right<4>(x) : right<6>(x), all(3)); } // two bits of every byte, from bit 2i on
INLINE Y spread(const uint8_t* p) { // 255 for every bit of four bytes that is set
    static constexpr uint8_t places[32] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 3},
                             bits[32] = {1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128};
    return meet(arrange(again(p), places), load(bits));
}

inline float half(const uint8_t* p) {
    float16_t v;
    std::memcpy(&v, p, 2);
    return float(v);
}
inline uint32_t word(const uint8_t* p) {
    uint32_t v;
    std::memcpy(&v, p, 4);
    return v;
}
// Eight numbers of one byte each, times `by`.
inline void eight(uint32_t a, uint32_t b, float by, float* out) {
    const uint32_t v[2] = {a, b};
    const auto h = vmovl_u8(vld1_u8(reinterpret_cast<const uint8_t*>(v)));
    vst1q_f32(out, vmulq_f32(vcvtq_f32_u32(vmovl_u16(vget_low_u16(h))), vdupq_n_f32(by)));
    vst1q_f32(out + 4, vmulq_f32(vcvtq_f32_u32(vmovl_high_u16(h)), vdupq_n_f32(by)));
}

// Eight numbers of 16 bits, each `step` bytes after the one before. They go into one register first: a processor waits if it has to read several numbers
// at once that were written one by one.
INLINE void halves(const uint8_t* p, size_t step, float* out) {
#if defined(__aarch64__)
    uint16x8_t v = vdupq_n_u16(0);
    v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p), v, 0), v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p + step), v, 1);
    v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p + 2 * step), v, 2), v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p + 3 * step), v, 3);
    v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p + 4 * step), v, 4), v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p + 5 * step), v, 5);
    v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p + 6 * step), v, 6), v = vld1q_lane_u16(reinterpret_cast<const uint16_t*>(p + 7 * step), v, 7);
    const float16x8_t h = vreinterpretq_f16_u16(v);
    vst1q_f32(out, vcvt_f32_f16(vget_low_f16(h)));
    vst1q_f32(out + 4, vcvt_high_f32_f16(h));
#else
    const auto at = [&](int i) __attribute__((always_inline)) {
        uint16_t v;
        std::memcpy(&v, p + size_t(i) * step, 2);
        return int(v);
    };
    __m128i a = _mm_cvtsi32_si128(at(0)), b = _mm_cvtsi32_si128(at(4));
    a = _mm_insert_epi16(a, at(1), 1), a = _mm_insert_epi16(a, at(2), 2), a = _mm_insert_epi16(a, at(3), 3);
    b = _mm_insert_epi16(b, at(5), 1), b = _mm_insert_epi16(b, at(6), 2), b = _mm_insert_epi16(b, at(7), 3);
    _mm256_storeu_ps(out, _mm256_cvtph_ps(_mm_unpacklo_epi64(a, b)));
#endif
}

// Every kind of blocks says how many weights and bytes a block has, how many factors there are for 32 weights, the largest whole number, whether
// something is added to them, and how much below zero they can be. open: the factors of up to 256 weights, and what is added. values: the whole numbers
// number 32j to 32j+31 of these weights.
struct Q80 { // eight bits
    static constexpr int COUNT = 32, BYTES = 34, PARTS = 1, MOST = 127, BELOW = 128;
    static constexpr bool ADDS = false;
    static INLINE void open(const uint8_t* p, int n, float* by, float*) {
        if (n == 8) return halves(p, BYTES, by);
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static INLINE Y values(const uint8_t* p, int j) { return load(p + BYTES * j + 2); }
};

struct Q40 {
    static constexpr int COUNT = 32, BYTES = 18, PARTS = 1, MOST = 8, BELOW = 8;
    static constexpr bool ADDS = false;
    static INLINE void open(const uint8_t* p, int n, float* by, float*) {
        if (n == 8) return halves(p, BYTES, by);
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static INLINE Y values(const uint8_t* p, int j) { return minus(nibbles(p + BYTES * j + 2), all(8)); }
};

struct Q41 {
    static constexpr int COUNT = 32, BYTES = 20, PARTS = 1, MOST = 15, BELOW = 0;
    static constexpr bool ADDS = true;
    static INLINE void open(const uint8_t* p, int n, float* by, float* add) {
        if (n == 8) return halves(p, BYTES, by), halves(p + 2, BYTES, add);
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j), add[j] = half(p + BYTES * j + 2);
    }
    static INLINE Y values(const uint8_t* p, int j) { return nibbles(p + BYTES * j + 4); }
};

struct Q50 {
    static constexpr int COUNT = 32, BYTES = 22, PARTS = 1, MOST = 16, BELOW = 16;
    static constexpr bool ADDS = false;
    static INLINE void open(const uint8_t* p, int n, float* by, float*) {
        if (n == 8) return halves(p, BYTES, by);
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static INLINE Y values(const uint8_t* p, int j) { // 16 is taken away where the fifth bit is not set
        p += BYTES * j + 2;
        return minus(nibbles(p + 4), without(all(16), spread(p)));
    }
};

struct Q51 {
    static constexpr int COUNT = 32, BYTES = 24, PARTS = 1, MOST = 31, BELOW = 0;
    static constexpr bool ADDS = true;
    static INLINE void open(const uint8_t* p, int n, float* by, float* add) {
        if (n == 8) return halves(p, BYTES, by), halves(p + 2, BYTES, add);
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j), add[j] = half(p + BYTES * j + 2);
    }
    static INLINE Y values(const uint8_t* p, int j) {
        p += BYTES * j + 4;
        return either(nibbles(p + 4), both(all(16), spread(p)));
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

struct MXFP4 {
    static constexpr int COUNT = 32, BYTES = 17, PARTS = 1, MOST = 12, BELOW = 12;
    static constexpr bool ADDS = false;
    alignas(16) static constexpr int8_t TABLE[16] = {0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12};
    static INLINE void open(const uint8_t* p, int n, float* by, float*) {
#if defined(__AVX512VNNI__)
        if (n == 8) { // the same numbers, faster there than with the table
            __m128i a = _mm_cvtsi32_si128(p[0]), b = _mm_cvtsi32_si128(p[4 * BYTES]);
            a = _mm_insert_epi8(a, p[BYTES], 1), a = _mm_insert_epi8(a, p[2 * BYTES], 2), a = _mm_insert_epi8(a, p[3 * BYTES], 3);
            b = _mm_insert_epi8(b, p[5 * BYTES], 1), b = _mm_insert_epi8(b, p[6 * BYTES], 2), b = _mm_insert_epi8(b, p[7 * BYTES], 3);
            const __m256i e = _mm256_cvtepu8_epi32(_mm_unpacklo_epi32(a, b)), one = _mm256_set1_epi32(1);
            const __m256i small = _mm256_sllv_epi32(_mm256_set1_epi32(0x00200000), e), large = _mm256_slli_epi32(_mm256_sub_epi32(e, one), 23);
            _mm256_storeu_si256(reinterpret_cast<__m256i*>(by), _mm256_blendv_epi8(small, large, _mm256_cmpgt_epi32(e, one)));
            return;
        }
#endif
        for (int j = 0; j < n; j++) by[j] = POWERS.v[p[BYTES * j]];
    }
    static INLINE const uint8_t* place(const uint8_t* p, int j) { return p + BYTES * j + 1; }
    static INLINE Y values(const uint8_t* p, int j) { return pick(TABLE, nibbles(place(p, j))); }
};

// Sixteen numbers that lie closer together near zero.
struct Uneven {
    static constexpr int PARTS = 1, MOST = 127, BELOW = 128;
    static constexpr bool ADDS = false;
    alignas(16) static constexpr int8_t TABLE[16] = {-127, -104, -83, -65, -49, -35, -22, -10, 1, 13, 25, 38, 53, 69, 89, 113};
};

struct IQ4NL : Uneven {
    static constexpr int COUNT = 32, BYTES = 18;
    static INLINE void open(const uint8_t* p, int n, float* by, float*) {
        if (n == 8) return halves(p, BYTES, by);
        for (int j = 0; j < n; j++) by[j] = half(p + BYTES * j);
    }
    static INLINE const uint8_t* place(const uint8_t* p, int j) { return p + BYTES * j + 2; }
    static INLINE Y values(const uint8_t* p, int j) { return pick(TABLE, nibbles(place(p, j))); }
};

struct IQ4XS : Uneven { // factor, two bits and four bits of eight smaller ones, numbers
    static constexpr int COUNT = 256, BYTES = 136;
    static void open(const uint8_t* p, int, float* by, float*) {
        const float d = half(p);
        const uint32_t top = p[2] | uint32_t(p[3]) << 8;
        for (int j = 0; j < 8; j++) by[j] = d * float(int((p[4 + j / 2] >> 4 * (j % 2) & 15) | (top >> 2 * j & 3) << 4) - 32);
    }
    static INLINE const uint8_t* place(const uint8_t* p, int j) { return p + 8 + 16 * j; }
    static INLINE Y values(const uint8_t* p, int j) { return pick(TABLE, nibbles(place(p, j))); }
};

// Eight factors and eight numbers to take away, each of six bits, in twelve bytes.
inline void sixes(const uint8_t* p, float d, float less, float* by, float* add) {
    const uint32_t a = word(p), b = word(p + 4), c = word(p + 8), six = 0x3f3f3f3f, four = 0x0f0f0f0f, top = 0x30303030;
    eight(a & six, (c & four) | (a >> 2 & top), d, by);
    eight(b & six, (c >> 4 & four) | (b >> 2 & top), -less, add);
}

struct Q4K { // two factors, sixes, numbers: 32 low halves of 32 bytes, then the high ones
    static constexpr int COUNT = 256, BYTES = 144, PARTS = 1, MOST = 15, BELOW = 0;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int, float* by, float* add) { sixes(p + 4, half(p), half(p + 2), by, add); }
    static INLINE Y values(const uint8_t* p, int j) {
        const Y x = load(p + 16 + 32 * (j / 2));
        return j % 2 ? right<4>(x) : low(x);
    }
};

struct Q5K { // the same with the fifth bits before the numbers: bit j of 32 bytes
    static constexpr int COUNT = 256, BYTES = 176, PARTS = 1, MOST = 31, BELOW = 0;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int, float* by, float* add) { sixes(p + 4, half(p), half(p + 2), by, add); }
    static INLINE Y values(const uint8_t* p, int j) {
        const Y x = load(p + 48 + 32 * (j / 2)), fifth = both(meet(load(p + 16), all(1 << j)), all(16));
        return either(j % 2 ? right<4>(x) : low(x), fifth);
    }
};

struct Q6K { // numbers, 128 times four bits and then two bits, 16 factors, and the one of all
    static constexpr int COUNT = 256, BYTES = 210, PARTS = 2, MOST = 32, BELOW = 32;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int, float* by, float*) {
        const float d = half(p + 208);
        for (int i = 0; i < 16; i++) by[i] = d * float(int8_t(p[192 + i]));
    }
    static INLINE Y values(const uint8_t* p, int j) {
        const Y x = load(p + 64 * (j / 4) + 32 * (j % 2)), t = two(load(p + 128 + 32 * (j / 4)), j % 4);
        return minus(either(j % 4 > 1 ? right<4>(x) : low(x), left<4>(t)), all(32));
    }
};

struct Q3K { // bit j of 32 bytes says that 4 is not taken away, then two bits of every number, 16 factors of six bits, and the one of all
    static constexpr int COUNT = 256, BYTES = 110, PARTS = 2, MOST = 4, BELOW = 4;
    static constexpr bool ADDS = false;
    static void open(const uint8_t* p, int, float* by, float*) {
        const float d = half(p + 108);
        const uint8_t* s = p + 96;
        for (int i = 0; i < 16; i++) by[i] = d * float(int((s[i % 8] >> (i < 8 ? 0 : 4) & 15) | (s[8 + i % 4] >> 2 * (i / 4) & 3) << 4) - 32);
    }
    static INLINE Y values(const uint8_t* p, int j) { return minus(two(load(p + 32 + 32 * (j / 4)), j % 4), without(all(4), meet(load(p), all(1 << j)))); }
};

struct Q2K { // 16 factors of four bits and 16 numbers to take away, numbers of two bits, and the factors of all
    static constexpr int COUNT = 256, BYTES = 84, PARTS = 2, MOST = 3, BELOW = 0;
    static constexpr bool ADDS = true;
    static void open(const uint8_t* p, int, float* by, float* add) {
        const float d = half(p + 80), less = half(p + 82);
        for (int i = 0; i < 16; i++) by[i] = d * float(p[i] & 15), add[i] = -less * float(p[i] >> 4);
    }
    static INLINE Y values(const uint8_t* p, int j) { return two(load(p + 16 + 32 * (j / 4)), j % 4); }
};

// The sums of 128 times the products with the high digits of the inputs plus those with the low ones, for four blocks of 32 weights: first[t] is that of
// the first 16 weights of block t, and second[t] that of the others. They are whole numbers and exact.
struct Sums {
    int32x4_t first, second;
};

#if defined(__aarch64__)
template <class T, bool> struct Weights {
    static constexpr int ABOVE = 0; // the weights are what they are
    int8x16_t v[8];

    template <int C> INLINE void read(const uint8_t* p, int j, std::integral_constant<int, C>) {
        UNROLL for (int t = 0; t < C; t++) {
            const Y y = T::values(p, j + t);
            v[2 * t] = first(y), v[2 * t + 1] = second(y);
        }
    }
    template <int C, bool WHOLE> INLINE Sums times(const int8_t* x, std::integral_constant<int, C>, std::bool_constant<WHOLE>) const {
        const auto zero = vdupq_n_s32(0);
        const auto join = [](int32x4_t h, int32x4_t l) __attribute__((always_inline)) { return vaddq_s32(vshlq_n_s32(h, 7), l); };
        const auto part = [&](const int8_t* y) __attribute__((always_inline)) { // the first and the second 16 weights of a block together
            int32x4_t d[4] = {zero, zero, zero, zero};
            UNROLL for (int t = 0; t < C; t++) d[t] = vdotq_s32(vdotq_s32(zero, v[2 * t], vld1q_s8(y + 64 * t)), v[2 * t + 1], vld1q_s8(y + 64 * t + 16));
            return vpaddq_s32(vpaddq_s32(d[0], d[1]), vpaddq_s32(d[2], d[3]));
        };
        const auto some = [&](int i, const int8_t* y) __attribute__((always_inline)) { // one of them
            const auto dot = [&](int t) __attribute__((always_inline)) { return vdotq_s32(zero, v[2 * t + i], vld1q_s8(y + 64 * t + 16 * i)); };
            return vpaddq_s32(vpaddq_s32(dot(0), dot(1)), vpaddq_s32(dot(2), dot(3)));
        };
        if constexpr (WHOLE)
            return {join(part(x), part(x + 32)), zero};
        else
            return {join(some(0, x), some(0, x + 32)), join(some(1, x), some(1, x + 32))};
    }
};
#else
// The instructions multiply numbers without a sign with signed ones. So the weights get something added that makes them 0 at least, and the sums of the
// inputs, times this, are taken away later. Without the newer instructions two products are added in 16 bits. There is no room for more than 8 bits less
// one, so large weights lend their sign to the inputs instead.
#if defined(__AVX512VNNI__) || defined(__AVXVNNI__)
constexpr bool WHOLE_SUMS = true; // in 32 bits
#else
constexpr bool WHOLE_SUMS = false;
#endif
// The table of a kind that has one, with this added.
template <class T, int ABOVE> struct Raised {
    alignas(16) int8_t v[16];
    constexpr Raised() : v() {
        for (int i = 0; i < 16; i++) v[i] = int8_t(T::TABLE[i] + ABOVE);
    }
};
template <class T, int ABOVE> constexpr Raised<T, ABOVE> RAISED;

#if defined(__AVX512VNNI__) || defined(__AVXVNNI__)
INLINE __m256i add4(__m256i s, __m256i w, __m256i x) { // the products of four numbers each, and s
#if defined(__AVX512VNNI__)
    return _mm256_dpbusd_epi32(s, w, x);
#else
    return _mm256_dpbusd_avx_epi32(s, w, x);
#endif
}
#endif

template <class T, bool WIDE> struct Weights { // WIDE: with registers of 64 bytes, see below
    static constexpr bool LENDS = !WHOLE_SUMS && T::BELOW > 64, TABLED = requires { T::TABLE; };
    static constexpr int ABOVE = LENDS ? 0 : T::BELOW;

    static INLINE Y above(const uint8_t* p, int j) {
        if constexpr (TABLED)
            return pick(RAISED<T, ABOVE>.v, nibbles(T::place(p, j)));
        else
            return _mm256_add_epi8(T::values(p, j), all(ABOVE));
    }
    Y v[4], size[LENDS ? 4 : 1];

    template <int C> INLINE void read(const uint8_t* p, int j, std::integral_constant<int, C>) {
        UNROLL for (int t = 0; t < C; t++) {
            v[t] = above(p, j + t);
            if constexpr (LENDS) size[t] = _mm256_abs_epi8(v[t]);
        }
    }
    INLINE __m256i sums(const int8_t* x, int t) const { // of the products with 32 inputs, in eight parts
        const Y high = _mm256_loadu_si256(reinterpret_cast<const Y*>(x)), low = _mm256_loadu_si256(reinterpret_cast<const Y*>(x + 32));
#if defined(__AVX512VNNI__) || defined(__AVXVNNI__)
        const __m256i none = _mm256_setzero_si256();
        return add4(_mm256_slli_epi32(add4(none, v[t], high), 7), v[t], low);
#else
        const auto pairs = [&](Y y) __attribute__((always_inline)) { // of two products, in 16 bits
            if constexpr (LENDS)
                return _mm256_maddubs_epi16(size[t], _mm256_sign_epi8(y, v[t]));
            else
                return _mm256_maddubs_epi16(v[t], y);
        };
        return _mm256_add_epi32(_mm256_madd_epi16(pairs(high), _mm256_set1_epi16(128)), _mm256_madd_epi16(pairs(low), _mm256_set1_epi16(1)));
#endif
    }
    template <int C, bool WHOLE> INLINE Sums times(const int8_t* x, std::integral_constant<int, C>, std::bool_constant<WHOLE>) const {
        __m256i d[4] = {_mm256_setzero_si256(), _mm256_setzero_si256(), _mm256_setzero_si256(), _mm256_setzero_si256()};
        UNROLL for (int t = 0; t < C; t++) d[t] = sums(x + 64 * t, t);
        return halves<WHOLE>(_mm256_hadd_epi32(_mm256_hadd_epi32(d[0], d[1]), _mm256_hadd_epi32(d[2], d[3])));
    }
    template <bool WHOLE> static INLINE Sums halves(__m256i s) {
        const __m128i a = _mm256_castsi256_si128(s), b = _mm256_extracti128_si256(s, 1);
        return {WHOLE ? _mm_add_epi32(a, b) : a, b};
    }
};

#if defined(__AVX512VNNI__)
template <class T> struct Weights<T, true> {
    static constexpr bool TABLED = requires { T::TABLE; };
    static constexpr int ABOVE = T::BELOW;
    __m512i v[4]; // twice the same 32: for the high digits and for the low ones, which lie side by side

    template <int C> INLINE void read(const uint8_t* p, int j, std::integral_constant<int, C>) {
        UNROLL for (int t = 0; t < C; t++) {
            if constexpr (TABLED) {
                const __m512i q = _mm512_broadcast_i32x4(_mm_loadu_si128(reinterpret_cast<const __m128i*>(T::place(p, j + t)))),
                              n = _mm512_and_si512(_mm512_srlv_epi64(q, _mm512_setr_epi64(0, 0, 4, 4, 0, 0, 4, 4)), _mm512_set1_epi8(15));
                v[t] = _mm512_shuffle_epi8(_mm512_broadcast_i32x4(_mm_load_si128(reinterpret_cast<const __m128i*>(RAISED<T, ABOVE>.v))), n);
            } else
                v[t] = _mm512_broadcast_i64x4(Weights<T, false>::above(p, j + t));
        }
    }
    template <int C, bool WHOLE> INLINE Sums times(const int8_t* x, std::integral_constant<int, C>, std::bool_constant<WHOLE>) const {
        __m512i d[4] = {_mm512_setzero_si512(), _mm512_setzero_si512(), _mm512_setzero_si512(), _mm512_setzero_si512()};
        UNROLL for (int t = 0; t < C; t++) d[t] = _mm512_dpbusd_epi32(d[t], v[t], _mm512_loadu_si512(x + 64 * t));
        const auto pairs = [](__m512i a, __m512i b) __attribute__((always_inline)) { return _mm512_add_epi32(_mm512_unpacklo_epi32(a, b), _mm512_unpackhi_epi32(a, b)); };
        const __m512i a = pairs(d[0], d[1]), b = pairs(d[2], d[3]), s = _mm512_add_epi32(_mm512_unpacklo_epi64(a, b), _mm512_unpackhi_epi64(a, b));
        return Weights<T, false>::template halves<WHOLE>(_mm256_add_epi32(_mm256_slli_epi32(_mm512_castsi512_si256(s), 7), _mm512_extracti64x4_epi64(s, 1)));
    }
};
#endif
#endif

// The sums of whole numbers over 16 or 32 weights are exact. As floating point numbers they are added in four lanes, in the order of the file, so the
// result is the same on every CPU, and for one row or several.
template <class T, int N> void dots(const uint8_t* p, size_t k, const Fed* in, float* y) {
#if defined(__AVX512VNNI__)
    using W = Weights<T, (N > 1)>; // for one row the narrow ones are faster
#else
    using W = Weights<T, false>;
#endif
    constexpr int P = T::PARTS, ABOVE = W::ABOVE;
    F sum[N];
    for (int r = 0; r < N; r++) sum[r] = vdupq_n_f32(0);
    for (size_t at = 0; at < k; at += GROUP, p += GROUP / T::COUNT * T::BYTES) {
        const int n = int(least(GROUP, k - at) / 32);
        alignas(16) float by[8 * P], add[8 * P];
        if (n < 8) std::memset(by, 0, sizeof by), std::memset(add, 0, sizeof add);
#if !defined(__aarch64__)
        ahead<GROUP / size_t(T::COUNT) * size_t(T::BYTES)>(p, DISTANCE.foreign);
#endif
        T::open(p, n, by, add);
        F factor[N][2 * P];
        for (int r = 0; r < N; r++) {
            float last[8] = {}; // the units after the last ones
            const float* u = in[r].unit + at / 32;
            if (n < 8) {
                for (int i = 0; i < n; i++) last[i] = u[i];
                u = last;
            }
            for (int h = 0; h < 2; h++) {
                const F v = vld1q_f32(u + 4 * h);
                if constexpr (P == 1) {
                    factor[r][h] = vmulq_f32(vld1q_f32(by + 4 * h), v);
                    if (T::ADDS) {
                        float some[4] = {};
                        const float* s = in[r].sum + at / 32 + 4 * h;
                        if (n < 8) {
                            for (int i = 4 * h; i < n && i < 4 * h + 4; i++) some[i - 4 * h] = s[i - 4 * h];
                            s = some;
                        }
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
            W w;
            w.read(p, j, count);
            UNROLL for (int r = 0; r < N; r++) {
                const Sums s = w.times(in[r].x + 2 * (at + size_t(j) * 32), count, std::bool_constant<P == 1>());
                const auto less = [&](int32x4_t v, const int32_t* all) __attribute__((always_inline)) { // without what was added to the weights
                    if constexpr (ABOVE > 0) v = vsubq_s32(v, vmulq_s32(vld1q_s32(all), vdupq_n_s32(ABOVE)));
                    return vcvtq_f32_s32(v);
                };
                if constexpr (P == 1)
                    sum[r] = vfmaq_f32(sum[r], less(s.first, in[r].total + at / 32 + j), factor[r][j / 4]);
                else {
                    const int32_t* const all = in[r].part + at / 16 + 2 * j;
                    sum[r] = vfmaq_f32(vfmaq_f32(sum[r], less(vzip1q_s32(s.first, s.second), all), factor[r][j / 2]), less(vzip2q_s32(s.first, s.second), all + 4), factor[r][j / 2 + 1]);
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

// The kinds that have products.
template <class... T> struct Kinds {
    static constexpr Product DOTS[] = {dot<T>...};
    template <class K> static constexpr int number() {
        int n = 0, found = 0;
        ((std::is_same_v<T, K> ? void(found = n) : void(), n++), ...);
        return found;
    }
};
using All = Kinds<Q40, Q41, Q50, Q51, Q80, Q2K, Q3K, Q4K, Q5K, Q6K, IQ4NL, IQ4XS, MXFP4>;
} // namespace foreign
} // namespace
} // namespace zd
