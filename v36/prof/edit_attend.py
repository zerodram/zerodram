class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120])
        s.t = s.t.replace(a, b)
    def cut(s, a, b, new):
        i = s.t.index(a); j = s.t.index(b, i)
        assert s.t.count(a) == 1
        s.t = s.t[:i] + new + s.t[j:]
    def w(s): open(s.p, 'w').write(s.t)
f = F('src/quads.hpp')
f.cut('// Some groups of values with their weights, from 0 to 32767.\n', '} // namespace zd', '''// The sums of values with weights from 0 to 32767. Four heads at a time, so that each value is loaded once for all of them.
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

// The products of N vectors of 128 bytes with eight others: [N][8].
template <int N> inline void eight_scores(const int8_t* x, const int8_t* q, int32_t* o) {
#ifdef __aarch64__
    for (int i = 0; i < 8; i += 2, x += 256) {
        int32x4_t s[N][2][2];
        for (auto& a : s)
            for (auto& b : a)
                for (auto& c : b) c = vdupq_n_s32(0);
        for (int d = 0; d < 128; d += 32) {
            const int8x16_t v[2][2] = {{vld1q_s8(x + d), vld1q_s8(x + d + 16)}, {vld1q_s8(x + 128 + d), vld1q_s8(x + 144 + d)}};
            UNROLL
            for (int j = 0; j < N; j++) {
                const int8x16_t a = vld1q_s8(q + 128 * j + d), b = vld1q_s8(q + 128 * j + d + 16);
                s[j][0][0] = vdotq_s32(s[j][0][0], v[0][0], a);
                s[j][0][1] = vdotq_s32(s[j][0][1], v[0][1], b);
                s[j][1][0] = vdotq_s32(s[j][1][0], v[1][0], a);
                s[j][1][1] = vdotq_s32(s[j][1][1], v[1][1], b);
            }
        }
        for (int j = 0; j < N; j++) {
            const int32x4_t t = vpaddq_s32(vaddq_s32(s[j][0][0], s[j][0][1]), vaddq_s32(s[j][1][0], s[j][1][1]));
            vst1_s32(o + 8 * j + i, vget_low_s32(vpaddq_s32(t, t)));
        }
    }
#else
    for (int j = 0; j < N; j++)
        for (int i = 0; i < 8; i++) {
            __m256i s = _mm256_setzero_si256();
            for (int d = 0; d < 128; d += 16)
                s = _mm256_add_epi32(s, _mm256_madd_epi16(_mm256_cvtepi8_epi16(_mm_loadu_si128(reinterpret_cast<const __m128i*>(x + 128 * i + d))),
                                                          _mm256_cvtepi8_epi16(_mm_loadu_si128(reinterpret_cast<const __m128i*>(q + 128 * j + d)))));
            const __m128i a = _mm_add_epi32(_mm256_castsi256_si128(s), _mm256_extracti128_si256(s, 1)), b = _mm_hadd_epi32(a, a);
            o[8 * j + i] = _mm_cvtsi128_si32(_mm_hadd_epi32(b, b));
        }
#endif
}

// The numbers of the `most` largest of some scores >= 0, in order. Of equal ones the first are taken.
struct Best {
    std::vector<uint32_t> bits, number; // of those that can still be among them
    uint32_t last = 0;                  // the smallest one of the search before: the next is often close to it

    void operator()(const float* score, int count, int most, int* o) {
        bits.resize(size_t(count));
        number.resize(size_t(count));
        std::memcpy(bits.data(), score, size_t(count) * 4);
        const uint32_t* from = nullptr; // number, if some have gone
        size_t n = size_t(count);
        // At least `most` are >= low, and fewer are >= high.
        uint32_t low = 0, high = 0;
        for (size_t i = 0; i < n; i++) high = bits[i] > high ? bits[i] : high;
        high++;
        const size_t want = size_t(most);
        uint32_t middle = last - last / 256; // a bit less
        for (bool first = true; high - low > 1; first = false) {
            if (!first || middle <= low || middle >= high) middle = low + (high - low) / 2;
            size_t c = 0;
            {
                uint32_t some = 0;
                for (size_t i = 0; i < n; i++) some += bits[i] >= middle;
                c = some;
            }
            if (c < want) {
                high = middle;
                continue;
            }
            low = middle;
            if (c == want) break;
            if (c > n - n / 4) continue;
            size_t k = 0;
            for (size_t i = 0; i < n; i++) {
                const uint32_t v = bits[i];
                bits[k] = v;
                number[k] = from ? from[i] : uint32_t(i);
                k += v >= middle;
            }
            from = number.data();
            n = k;
        }
        last = low;
        size_t more = 0; // of the smallest ones
        for (size_t i = 0; i < n; i++) more += bits[i] > low;
        more = want - more;
        size_t k = 0;
        for (size_t i = 0; i < n && k < want; i++) {
            if (bits[i] < low || (bits[i] == low && !more)) continue;
            more -= bits[i] == low;
            o[k++] = from ? int(from[i]) : int(i);
        }
    }
};
''')
f.ch('#include <cstdint>\n#include <cstring>\n', '#include <cstdint>\n#include <cstring>\n#include <vector>\n')
f.w()

f = F('src/branched.hpp')
f.ch('''    static float shares(float* score, const float* scale, size_t count, float top, float rest, int32_t* w) {
''', '''    template <class W> static float shares(float* score, const float* scale, size_t count, float top, float rest, W* w) {
''')
f.ch('''        for (size_t i = 0; i < four; i += 4) vst1q_s32(w + i, vcvtnq_s32_f32(vmulq_f32(vld1q_f32(score + i), back)));
''', '''        for (size_t i = 0; i < four; i += 4) {
            const int32x4_t v = vcvtnq_s32_f32(vmulq_f32(vld1q_f32(score + i), back));
            if constexpr (sizeof(W) == 2)
                vst1_s16(w + i, vqmovn_s32(v));
            else
                vst1q_s32(w + i, v);
        }
''')
f.w()

f = F('src/hybrid.hpp')
f.ch('''            thread_local std::vector<float> score;
            thread_local std::vector<int> best;
            thread_local std::vector<int8_t> code;
            score.assign(size_t(all), 0.f);
            code.resize(size_t(UNIT));
            const Flow& past = flow(q.s);
            const float* t = turn(r);
            for (int j = 0; j < asks; j++) {
                float v[UNIT];
                unit(first(r) + 2 * A + 2 * G * hd + j * UNIT, f.iq, v, UNIT, m.h.eps);
                rope(v, v, t, t + PAIRS, 16, 2 * PAIRS);
                const float own = narrow(v, UNIT, code.data());
                for (int g = 0; g < all;) {
                    const Bytes x = past.index(p, g * GROUP / R);
                    for (int i = 0; i < R / GROUP && g < all; i++, g++)
                        if (const int32_t s = dot(code.data(), x.row(i), UNIT); s > 0) score[size_t(g)] += float(s) * (own * x.scale[i]);
                }
            }
            best.resize(size_t(all));
            std::iota(best.begin(), best.end(), 0);
            const auto good = best.begin() + reach;
            std::nth_element(best.begin(), good, best.end(), [&](int u, int v) {
                return score[size_t(u)] != score[size_t(v)] ? score[size_t(u)] > score[size_t(v)] : u < v;
            });
            std::sort(best.begin(), good);
            for (auto i = best.begin(); i < good; ++i) see(*i * GROUP, GROUP);
''', '''            thread_local std::vector<float> score;
            thread_local std::vector<int> best;
            thread_local Best find;
            constexpr int EIGHT = R / GROUP;
            static_assert(EIGHT == 8 && UNIT == 128);
            score.resize(size_t(all + EIGHT));
            const Flow& past = flow(q.s);
            const float* t = turn(r);
            for (int j = 0; j < asks; j += 4) {
                int8_t code[4 * UNIT] = {};
                float own[4] = {};
                for (int i = j; i < std::min(asks, j + 4); i++) {
                    float v[UNIT];
                    unit(first(r) + 2 * A + 2 * G * hd + i * UNIT, f.iq, v, UNIT, m.h.eps);
                    rope(v, v, t, t + PAIRS, 16, 2 * PAIRS);
                    own[i - j] = narrow(v, UNIT, code + (i - j) * UNIT);
                }
                for (int g = 0; g < all; g += EIGHT) {
                    const Bytes x = past.index(p, g / EIGHT);
                    int32_t s[4 * EIGHT];
                    eight_scores<4>(x.x, code, s);
                    for (int d = 0; d < EIGHT; d += 4) {
                        const F scale = vld1q_f32(x.scale + d);
                        F v = j ? vld1q_f32(&score[size_t(g + d)]) : vdupq_n_f32(0);
                        for (int i = 0; i < 4; i++)
                            v = vaddq_f32(v, vmulq_f32(vcvtq_f32_s32(vmaxq_s32(vld1q_s32(s + i * EIGHT + d), vdupq_n_s32(0))), vmulq_n_f32(scale, own[i])));
                        vst1q_f32(&score[size_t(g + d)], v);
                    }
                }
            }
            best.resize(size_t(reach));
            find(score.data(), all, reach, best.data());
            for (const int g : best) see(g * GROUP, GROUP);
''')
f.ch('''            std::vector<const int8_t*> key, value, some;
            std::vector<float> unit, scale, score;
            std::vector<int32_t> w;
            std::vector<QuadWeights> weight;
        };
''', '''            std::vector<const int8_t*> key, value;
            std::vector<float> unit, scale, score;
            std::vector<int16_t> w;
            QuadSums sums;
        };
''')
f.cut('''        o.w.resize(four);
        o.weight.clear();
''', '''        for (int j = 0; j < many; j++) {
            const int h4 = from + j;
''', '''        const size_t step = (four + 15) / 16 * 16;
        o.w.resize(size_t(many) * step);
        int32_t sum[8 * 512];
        float by[8];
        for (int j = 0; j < many; j++) {
            float* v = &o.score[size_t(j) * four];
            float most = vmaxvq_f32(top[j]);
            for (size_t t = count / GROUP * GROUP; t < count; t++) most = std::max(most, v[t]);
            int16_t* const w = &o.w[size_t(j) * step];
            by[j] = shares(v, o.scale.data(), count, most, 0, w);
            std::fill(w + four, w + step, int16_t(0));
        }
        o.sums(o.value, int(groups), o.w.data(), step, many, hd, sum);
''')
f.w()
