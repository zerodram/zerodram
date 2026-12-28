// Attention over keys and values in bytes that lie together for groups of four tokens. A product then takes four numbers of
// a token, or the same number of four tokens, so nothing has to be turned around first. All sums are exact.
#pragma once
#include "port.hpp"
#include "unroll.hpp"
#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstring>
#include <functional>
#include <vector>

namespace zd {
// Where the d-th number of token t is in a group, t < 4.
inline int key_place(int d, int t) { return d / 4 * 16 + t * 4 + d % 4; }
inline int value_place(int d, int t) { return d * 4 + t; }

inline void place_key(const int8_t* x, int dims, int8_t* group, int t) {
    for (int d = 0; d < dims; d += 4) std::memcpy(group + key_place(d, t), x + d, 4);
}
inline void place_value(const int8_t* x, int dims, int8_t* group, int t) {
    for (int d = 0; d < dims; d++) group[value_place(d, t)] = x[d];
}

// The products of N queries [N][dims] with the keys of four tokens: [N][4]. dims: a multiple of 16.
template <int N> inline void quad_scores(const int8_t* key, const int8_t* query, int dims, int32_t* o) {
#ifdef __aarch64__
    int32x4_t s[N], u[N];
    for (int j = 0; j < N; j++) s[j] = u[j] = vdupq_n_s32(0);
    for (int d = 0; d < dims; d += 16, key += 64) {
        const int8x16_t k0 = vld1q_s8(key), k1 = vld1q_s8(key + 16), k2 = vld1q_s8(key + 32), k3 = vld1q_s8(key + 48);
        UNROLL
        for (int j = 0; j < N; j++) {
            const int8x16_t q = vld1q_s8(query + j * dims + d);
            s[j] = vdotq_laneq_s32(vdotq_laneq_s32(s[j], k0, q, 0), k1, q, 1);
            u[j] = vdotq_laneq_s32(vdotq_laneq_s32(u[j], k2, q, 2), k3, q, 3);
        }
    }
    for (int j = 0; j < N; j++) vst1q_s32(o + 4 * j, vaddq_s32(s[j], u[j]));
#else
    for (int j = 0; j < N; j++) {
        __m256i s = _mm256_setzero_si256();
        for (int d = 0; d < dims; d += 4) {
            int32_t four;
            std::memcpy(&four, query + j * dims + d, 4);
            const __m256i q = _mm256_cvtepi8_epi16(_mm_set1_epi32(four)),
                          k = _mm256_cvtepi8_epi16(_mm_loadu_si128(reinterpret_cast<const __m128i*>(key + d * 4)));
            s = _mm256_add_epi32(s, _mm256_madd_epi16(q, k));
        }
        _mm_storeu_si128(reinterpret_cast<__m128i*>(o + 4 * j),
                         _mm_hadd_epi32(_mm256_castsi256_si128(s), _mm256_extracti128_si256(s, 1)));
    }
#endif
}

inline void quad_scores(const int8_t* key, const int8_t* query, int heads, int dims, int32_t* o) {
    for (; heads >= 8; heads -= 8, query += 8 * dims, o += 32) quad_scores<8>(key, query, dims, o);
    for (; heads >= 4; heads -= 4, query += 4 * dims, o += 16) quad_scores<4>(key, query, dims, o);
    for (; heads > 0; heads--, query += dims, o += 4) quad_scores<1>(key, query, dims, o);
}

// The sums of values with weights from 0 to 32767. Four heads at a time, so that each value is loaded once for all of them.
struct QuadSums {
#ifdef __aarch64__
    static constexpr int MOST = 127 * 257; // that two bytes with a sign can hold: low + 256 * high

    std::vector<int8_t> low, high; // [groups][4 heads][4 tokens]
    std::vector<const int8_t*> heavy; // the groups with weights above 127. Most have none

    // The values from 4 * k to 4 * k + 16 of all groups, times one byte of the weights.
    static void sum(const int8_t* const* value, const int8_t* w, int groups, int from, int32x4_t (&s)[4][4]) {
        for (auto& h : s)
            for (auto& v : h) v = vdupq_n_s32(0);
        for (int i = 0; i < groups; i++) {
            __builtin_prefetch(value[i + 8] + from * 4);
            const int8x16_t u = vld1q_s8(w + 16 * i);
            UNROLL
            for (int k = 0; k < 4; k++) {
                const int8x16_t v = vld1q_s8(value[i] + from * 4 + 16 * k);
                s[0][k] = vdotq_laneq_s32(s[0][k], v, u, 0);
                s[1][k] = vdotq_laneq_s32(s[1][k], v, u, 1);
                s[2][k] = vdotq_laneq_s32(s[2][k], v, u, 2);
                s[3][k] = vdotq_laneq_s32(s[3][k], v, u, 3);
            }
        }
    }

    static void turn(int8x16_t (&x)[4]) { // of four heads with four groups each
        const int32x4_t a = vreinterpretq_s32_s8(x[0]), b = vreinterpretq_s32_s8(x[1]), c = vreinterpretq_s32_s8(x[2]), d = vreinterpretq_s32_s8(x[3]);
        const int64x2_t e = vreinterpretq_s64_s32(vtrn1q_s32(a, b)), f = vreinterpretq_s64_s32(vtrn2q_s32(a, b)),
                        g = vreinterpretq_s64_s32(vtrn1q_s32(c, d)), h = vreinterpretq_s64_s32(vtrn2q_s32(c, d));
        x[0] = vreinterpretq_s8_s64(vtrn1q_s64(e, g));
        x[1] = vreinterpretq_s8_s64(vtrn1q_s64(f, h));
        x[2] = vreinterpretq_s8_s64(vtrn2q_s64(e, g));
        x[3] = vreinterpretq_s8_s64(vtrn2q_s64(f, h));
    }

    // value: [groups], and room for some more. w: [heads][step], step: a multiple of 16, zeros after the last group.
    // o: [heads][dims], dims: a multiple of 16.
    void operator()(std::vector<const int8_t*>& value, int groups, const int16_t* w, size_t step, int heads, int dims, int32_t* o) {
        const size_t room = size_t(groups + 3) / 4 * 4;
        value.resize(size_t(groups) + 8, value[0]);
        low.resize(room * 16);
        high.resize(room * 16);
        heavy.resize(room + 8);
        const int16x8_t top = vdupq_n_s16(MOST);
        for (int from = 0; from < heads; from += 4) {
            const int some = heads - from < 4 ? heads - from : 4;
            size_t count = 0;
            int16x8_t most = vdupq_n_s16(0);
            for (int i = 0; i < groups; i += 4) {
                int8x16_t a[4], b[4];
                for (int h = 0; h < 4; h++) {
                    a[h] = b[h] = vdupq_n_s8(0);
                    if (h >= some) continue;
                    const int16_t* const p = w + size_t(from + h) * step + 4 * i;
                    const int16x8_t x = vld1q_s16(p), y = vld1q_s16(p + 8), u = vminq_s16(x, top), v = vminq_s16(y, top);
                    most = vmaxq_s16(most, vmaxq_s16(x, y));
                    a[h] = vuzp1q_s8(vreinterpretq_s8_s16(u), vreinterpretq_s8_s16(v));
                    b[h] = vqrshrn_high_n_s16(vqrshrn_n_s16(u, 8), v, 8);
                }
                turn(a);
                turn(b);
                for (int g = 0; g < 4; g++) {
                    vst1q_s8(&low[size_t(i + g) * 16], a[g]);
                    if (i + g >= groups) continue;
                    vst1q_s8(&high[count * 16], b[g]);
                    heavy[count] = value[size_t(i + g)];
                    count += vmaxvq_u32(vreinterpretq_u32_s8(b[g])) != 0;
                }
            }
            for (size_t i = count; i < count + 8; i++) heavy[i] = value[0];
            for (int d = 0; d < dims; d += 16) {
                int32x4_t s[4][4], t[4][4];
                sum(value.data(), low.data(), groups, d, s);
                sum(heavy.data(), high.data(), int(count), d, t);
                for (int h = 0; h < some; h++)
                    for (int k = 0; k < 4; k++) vst1q_s32(o + (from + h) * dims + d + 4 * k, vaddq_s32(s[h][k], vshlq_n_s32(t[h][k], 8)));
            }
            if (vmaxvq_s16(most) <= MOST) continue;
            for (int h = from; h < from + some; h++) // what the two bytes cannot hold
                for (int t = 0; t < 4 * groups; t++)
                    if (const int more = w[size_t(h) * step + size_t(t)] - MOST; more > 0)
                        for (int d = 0; d < dims; d++) o[h * dims + d] += more * value[size_t(t / 4)][value_place(d, t % 4)];
        }
    }
#else
    std::vector<const int8_t*> some;
    std::vector<int64_t> four; // weights of 16 bits

    void operator()(std::vector<const int8_t*>& value, int groups, const int16_t* w, size_t step, int heads, int dims, int32_t* o) {
        for (int h = 0; h < heads; h++) {
            some.clear();
            four.clear();
            for (int i = 0; i < groups; i++) {
                int64_t v;
                std::memcpy(&v, w + size_t(h) * step + 4 * i, 8);
                if (!v) continue;
                some.push_back(value[size_t(i)]);
                four.push_back(v);
            }
            for (int d = 0; d < dims; d += 16) {
                __m256i s[4];
                for (auto& v : s) v = _mm256_setzero_si256();
                for (size_t i = 0; i < some.size(); i++) {
                    const int8_t* x = some[i] + d * 4;
                    const __m256i a = _mm256_set1_epi64x(four[i]);
                    for (int k = 0; k < 4; k++)
                        s[k] = _mm256_add_epi32(
                            s[k], _mm256_madd_epi16(_mm256_cvtepi8_epi16(_mm_loadu_si128(reinterpret_cast<const __m128i*>(x + 16 * k))), a));
                }
                for (int k = 0; k < 4; k++)
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(o + h * dims + d + 4 * k),
                                     _mm_hadd_epi32(_mm256_castsi256_si128(s[k]), _mm256_extracti128_si256(s[k], 1)));
            }
        }
    }
#endif
};

// 32 vectors of 128 bytes with their scales: four numbers of each, then the next four.
struct Leaf {
    static constexpr int KEYS = 32, DIMS = 128, ASKS = 4;
    int8_t key[DIMS / 4][KEYS][4];
    float scale[KEYS];

    void put(int i, const int8_t* x, float s) {
        for (int d = 0; d < DIMS / 4; d++) std::memcpy(key[d][i], x + 4 * d, 4);
        scale[i] = s;
    }
    float get(int i, int8_t* x) const {
        for (int d = 0; d < DIMS / 4; d++) std::memcpy(x + 4 * d, key[d][i], 4);
        return scale[i];
    }

    // The scores of these keys for four queries [4][128] of a token: the sum of what is above zero, times own times scale.
    // more: they are added to those of other queries.
    void scores(const int8_t* query, const float* own, bool more, float* o) const {
        int32_t sum[ASKS][KEYS];
#ifdef __aarch64__
        for (int h = 0; h < KEYS; h += 16) {
            int32x4_t s[ASKS][4];
            for (auto& a : s)
                for (auto& b : a) b = vdupq_n_s32(0);
            const int8_t* x = key[0][h];
            for (int d = 0; d < DIMS; d += 16) {
                const int8x16_t q[ASKS] = {vld1q_s8(query + d), vld1q_s8(query + DIMS + d), vld1q_s8(query + 2 * DIMS + d), vld1q_s8(query + 3 * DIMS + d)};
                const auto quad = [&]<int E>() {
                    const int8x16_t v[4] = {vld1q_s8(x), vld1q_s8(x + 16), vld1q_s8(x + 32), vld1q_s8(x + 48)};
                    UNROLL
                    for (int j = 0; j < ASKS; j++) {
                        s[j][0] = vdotq_laneq_s32(s[j][0], v[0], q[j], E);
                        s[j][1] = vdotq_laneq_s32(s[j][1], v[1], q[j], E);
                        s[j][2] = vdotq_laneq_s32(s[j][2], v[2], q[j], E);
                        s[j][3] = vdotq_laneq_s32(s[j][3], v[3], q[j], E);
                    }
                    x += 4 * KEYS;
                };
                quad.template operator()<0>();
                quad.template operator()<1>();
                quad.template operator()<2>();
                quad.template operator()<3>();
            }
            for (int j = 0; j < ASKS; j++)
                for (int c = 0; c < 4; c++) vst1q_s32(sum[j] + h + 4 * c, s[j][c]);
        }
#else
        __m256i q[ASKS][DIMS / 4];
        for (int j = 0; j < ASKS; j++)
            for (int d = 0; d < DIMS / 4; d++) {
                int32_t four;
                std::memcpy(&four, query + j * DIMS + 4 * d, 4);
                q[j][d] = _mm256_cvtepi8_epi16(_mm_set1_epi32(four));
            }
        for (int h = 0; h < KEYS; h += 4) {
            __m256i s[ASKS];
            for (auto& v : s) v = _mm256_setzero_si256();
            for (int d = 0; d < DIMS / 4; d++) {
                const __m256i k = _mm256_cvtepi8_epi16(_mm_loadu_si128(reinterpret_cast<const __m128i*>(key[d][h])));
                for (int j = 0; j < ASKS; j++) s[j] = _mm256_add_epi32(s[j], _mm256_madd_epi16(k, q[j][d]));
            }
            for (int j = 0; j < ASKS; j++)
                _mm_storeu_si128(reinterpret_cast<__m128i*>(sum[j] + h), _mm_hadd_epi32(_mm256_castsi256_si128(s[j]), _mm256_extracti128_si256(s[j], 1)));
        }
#endif
        weigh(sum, own, more, o);
    }
    // The same if somebody has the products already.
    void weigh(const int32_t (*sum)[KEYS], const float* own, bool more, float* o) const {
        for (int i = 0; i < KEYS; i += 4) {
            const float32x4_t by = vld1q_f32(scale + i);
            float32x4_t v = more ? vld1q_f32(o + i) : vdupq_n_f32(0);
            for (int j = 0; j < ASKS; j++)
                v = vaddq_f32(v, vmulq_f32(vcvtq_f32_s32(vmaxq_s32(vld1q_s32(sum[j] + i), vdupq_n_s32(0))), vmulq_n_f32(by, own[j])));
            vst1q_f32(o + i, v);
        }
    }
};

// The numbers of the `most` largest of many scores >= 0, which come from the last one to the first one. Of equal ones the first are
// taken.
// A score that about `rank` of n others reach. It costs little and is not exact.
inline float about(const float* score, int n, int rank) { // n: a multiple of 4
    float32x4_t top = vdupq_n_f32(0);
    for (int i = 0; i < n; i += 4) top = vmaxq_f32(top, vld1q_f32(score + i));
    float at = 0;
    for (float step = vmaxvq_f32(top) / 2, i = 0; i < 8; i++, step /= 2) {
        const float32x4_t v = vdupq_n_f32(at + step);
        int32x4_t count = vdupq_n_s32(0);
        for (int k = 0; k < n; k += 4) count = vsubq_s32(count, vreinterpretq_s32_u32(vcgeq_f32(vld1q_f32(score + k), v)));
        if (vaddvq_s32(count) >= rank) at += step;
    }
    return at;
}

class Top {
    std::vector<uint64_t> all; // the score, and the number so that a smaller one is better
    size_t n = 0, most = 0;
    float low = -1; // no worse one is among them

    void trim() {
        if (n <= most) return;
        std::nth_element(all.begin(), all.begin() + ptrdiff_t(most) - 1, all.begin() + ptrdiff_t(n), std::greater<>());
        n = most;
        const uint32_t bits = uint32_t(all[n - 1] >> 32);
        std::memcpy(&low, &bits, 4);
    }

public:
    // least: only those from this score on are of interest. If there are not enough() of them in the end, it was too high.
    void begin(int count, float least = -1) {
        most = size_t(count);
        n = 0;
        low = least;
        all.resize(4 * most + 2 * Leaf::KEYS);
    }
    bool enough() const { return n >= most; }

    void add(const float* score, int count, int first) { // up to 32
        const auto keep = [&](int i) {
            uint32_t bits;
            std::memcpy(&bits, score + i, 4);
            all[n++] = uint64_t(bits) << 32 | ~uint32_t(first + i);
        };
#ifdef __aarch64__
        if (count == Leaf::KEYS) {
            const float32x4_t v = vdupq_n_f32(low);
            const auto eight = [&](int i) { return vuzp1q_u16(vreinterpretq_u16_u32(vcgeq_f32(vld1q_f32(score + i), v)), vreinterpretq_u16_u32(vcgeq_f32(vld1q_f32(score + i + 4), v))); };
            for (int i = 0; i < count; i += 16) { // four bits for each of 16
                const uint8x16_t in = vuzp1q_u8(vreinterpretq_u8_u16(eight(i)), vreinterpretq_u8_u16(eight(i + 8)));
                uint64_t bits = vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(vreinterpretq_u16_u8(in), 4)), 0) & 0x1111111111111111;
                for (; bits; bits &= bits - 1) keep(i + std::countr_zero(bits) / 4);
            }
        } else
#endif
            for (int i = 0; i < count; i++)
                if (score[i] >= low) keep(i);
        if (n > 4 * most) trim();
    }

    void add(const Top& o) {
        trim();
        for (size_t i = 0; i < o.n; i++) {
            if (n == all.size()) trim();
            all[n++] = o.all[i];
        }
    }

    void take(std::vector<int>& o) { // in order
        trim();
        o.resize(n);
        for (size_t i = 0; i < n; i++) o[i] = int(~uint32_t(all[i]));
        std::sort(o.begin(), o.end());
    }
};
} // namespace zd
