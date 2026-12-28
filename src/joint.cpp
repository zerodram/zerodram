// The products of joint.hpp.
#include "joint.hpp"
#include "lanes.hpp"
#include "unroll.hpp"
#include <cstring>
#include <utility>

#if defined(__aarch64__)
namespace zd {
namespace {
// `bits` bits of vector `v`, from bit `at` on, are those of lane `lane` from bit `up` on: what spread() in lanes.hpp does.
struct Part {
    int8_t v, at, bits, lane, up;
};
constexpr int PARTS = 10; // most of them
template <int B> struct Parts;
template <> struct Parts<1> {
    static constexpr Part P[8] = {{0, 0, 1, 0, 0}, {0, 1, 1, 1, 0}, {0, 2, 1, 2, 0}, {0, 3, 1, 3, 0},
                                  {0, 4, 1, 4, 0}, {0, 5, 1, 5, 0}, {0, 6, 1, 6, 0}, {0, 7, 1, 7, 0}};
};
template <> struct Parts<2> {
    static constexpr Part P[8] = {{0, 0, 2, 0, 0}, {0, 2, 2, 2, 0}, {0, 4, 2, 4, 0}, {0, 6, 2, 6, 0},
                                  {1, 0, 2, 1, 0}, {1, 2, 2, 3, 0}, {1, 4, 2, 5, 0}, {1, 6, 2, 7, 0}};
};
template <> struct Parts<3> {
    static constexpr Part P[10] = {{0, 0, 3, 0, 0}, {0, 3, 3, 3, 0}, {0, 6, 2, 6, 1}, {1, 0, 3, 1, 0}, {1, 3, 3, 4, 0},
                                   {1, 6, 2, 7, 1}, {2, 0, 3, 2, 0}, {2, 3, 3, 5, 0}, {2, 6, 1, 7, 0}, {2, 7, 1, 6, 0}};
};
template <> struct Parts<4> {
    static constexpr Part P[8] = {{0, 0, 4, 0, 0}, {0, 4, 4, 4, 0}, {1, 0, 4, 1, 0}, {1, 4, 4, 5, 0},
                                  {2, 0, 4, 2, 0}, {2, 4, 4, 6, 0}, {3, 0, 4, 3, 0}, {3, 4, 4, 7, 0}};
};
template <int B> constexpr int COUNT = B < 5 ? int(sizeof(Parts<B < 5 ? B : 1>::P) / sizeof(Part)) : 8;

inline int8x16_t four(const int8_t* x) { return vreinterpretq_s8_s32(vld1q_dup_s32(reinterpret_cast<const int32_t*>(x))); }

// Blocks times N rows, into the sums of the parts, or of the lanes if there are more than 4 bits.
template <int B, int N>
__attribute__((noinline)) void go(const uint8_t* p, const uint8_t* group, int n, const int8_t* const* x, const int8_t* const* z,
                                  int32x4_t (*sum)[PARTS]) {
    constexpr int M = COUNT<B>;
    int32x4_t a[N][M];
    for (int r = 0; r < N; r++) std::memcpy(a[r], sum[r], sizeof a[r]);
    for (int k = 0; k < n; k++, p += 16 * B) {
        const size_t g = size_t(group[k]) * 4;
        int8x16_t c[N];
        uint32_t some = 0;
        UNROLL
        for (int r = 0; r < N; r++) {
            c[r] = four(x[r] + g);
            uint32_t e;
            std::memcpy(&e, z[r] + g, 4);
            some |= e;
        }
        uint8x16_t v[B], o[8];
        UNROLL
        for (int i = 0; i < B; i++) v[i] = vld1q_u8(p + 16 * i);
        if constexpr (B > 4) spread<B>(v, o);
        UNROLL
        for (int i = 0; i < M; i++) {
            int8x16_t w;
            if constexpr (B > 4)
                w = vreinterpretq_s8_u8(o[i]);
            else {
                constexpr const Part(&P)[M] = Parts<B>::P;
                const int top = P[i].at + P[i].bits;
                w = vreinterpretq_s8_u8(top == 8 ? v[P[i].v] : vandq_u8(v[P[i].v], vdupq_n_u8(uint8_t((1 << top) - 1))));
            }
            UNROLL
            for (int r = 0; r < N; r++) a[r][i] = vdotq_s32(a[r][i], w, c[r]);
            if (__builtin_expect(some != 0, 0))
                for (int r = 0; r < N; r++) a[r][i] = vdotq_s32(a[r][i], w, four(z[r] + g));
        }
    }
    for (int r = 0; r < N; r++) std::memcpy(sum[r], a[r], sizeof a[r]);
}

// Adds what the sums of one kind say to o. all: the sum of the inputs.
template <int B, int T> inline void close(const int32x4_t* s, int64_t all, int32x4_t* o) {
    // The sum of x*t*(2y+1) is 2t times that of x*(y+2^(b-1)), plus this times the sum of x. Bytes with a sign lack 128.
    const int32x4_t fix = vdupq_n_s32(int32_t(all * (B == 8 ? T : -T * ((1 << B) - 1))));
    int32x4_t lane[8] = {};
    if constexpr (B > 4)
        std::memcpy(lane, s, sizeof lane);
    else {
        constexpr const Part(&P)[COUNT<B>] = Parts<B>::P;
        const int32x4_t sign = vdupq_n_s32(int32_t(all * 128));
        UNROLL
        for (int i = 0; i < COUNT<B>; i++) {
            const Part q = P[i];
            int32x4_t v = q.at ? vsubq_s32(s[i], s[i - 1]) : s[i];
            if (q.at + q.bits == 8) v = vaddq_s32(v, sign);
            lane[q.lane] = vaddq_s32(lane[q.lane], vshlq_s32(v, vdupq_n_s32(q.up - q.at)));
        }
    }
    UNROLL
    for (int j = 0; j < 8; j++) o[j] = vaddq_s32(vmlaq_n_s32(o[j], lane[j], 2 * T), fix);
}
} // namespace

void joint_dot(const Tree& t, int panel, int rows, const Row* x, int32_t* acc, int from, int to) {
    for (int r = 0; r < rows; r += 2) {
        const int N = rows - r > 1 ? 2 : 1;
        int32x4_t sum[KINDS][2][PARTS]; // only those of the kinds that occur are touched
        int64_t all[KINDS][2];
        uint32_t used = 0;
        blocks<Joint>(t, panel, [&]<int B, int T>(int first, const uint8_t* group, int n, const uint8_t* p) {
            constexpr int K = B - 1 + 8 * (T - 2);
            if (!(used >> K & 1)) {
                used |= 1u << K;
                std::memset(sum[K], 0, sizeof sum[K]);
                all[K][0] = all[K][1] = 0;
            }
            const int8_t *a[2], *z[2];
            for (int j = 0; j < N; j++) {
                a[j] = x[r + j].x + 4 * first;
                z[j] = x[r + j].rest + 4 * first;
                const int32_t* own = x[r + j].sum + first;
                int64_t s = 0;
                for (int i = 0; i < n; i++) s += own[group[i]];
                all[K][j] += s;
            }
            (N == 1 ? go<B, 1> : go<B, 2>)(p, group, n, a, z, sum[K]);
        }, from, to);
        for (int j = 0; j < N; j++) {
            int32x4_t o[8] = {};
            [&]<int... I>(std::integer_sequence<int, I...>) {
                const auto one = [&]<int K>() {
                    if constexpr (Joint::kind(K).bits > 0)
                        if (used >> K & 1) close<Joint::kind(K).bits, Joint::kind(K).by>(sum[K][j], all[K][j], o);
                };
                (one.template operator()<I>(), ...);
            }(std::make_integer_sequence<int, KINDS>());
            for (int i = 0; i < 8; i++) vst1q_s32(acc + R * (r + j) + 4 * i, o[i]);
        }
    }
}
} // namespace zd
#endif
