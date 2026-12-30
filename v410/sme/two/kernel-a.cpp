#include "planes.hpp"
#include <arm_neon.h>
#include <arm_sme.h>
#include <cstring>
#ifndef FARTHER
#define FARTHER 10240
#endif
#ifndef WAY
#define WAY "pldl2keep"
#endif
namespace pl {
// 16 numbers at once: their bits, those of 4 neighbours together, planes 0 to 7 in the low halves of 8 bytes and planes 8 to 15 in the high ones.
static inline void bits(uint8x16_t lo, uint8x16_t hi, uint64_t* o) {
    // Every byte of lo and hi is one number. 4 numbers make a word: transpose 8x4 bits.
    const uint8x16_t a = vandq_u8(lo, vdupq_n_u8(0x0f));
    (void)a;
    for (int j = 0; j < 4; j++) {
        uint64_t v = 0;
        uint8_t l[16], h[16];
        vst1q_u8(l, lo); vst1q_u8(h, hi);
        for (int i = 0; i < 4; i++) for (int p = 0; p < 8; p++) v |= uint64_t(l[4 * j + i] >> p & 1) << (8 * p + i) | uint64_t(h[4 * j + i] >> p & 1) << (8 * p + 4 + i);
        o[j] = v;
    }
}
void table(const int8_t* x, const int8_t* rest, int k, uint64_t* out) {
    // For 4 numbers a, b, c, d of 16 bits: byte p has the bits p of all in the low half, and the bits p + 8 in the high half.
    static const uint8_t UP[16] = {0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2}; (void)UP;
    for (int t = 2; t < 4; t++) {
        for (int i = 0; i < k; i += 16) {
            const int8x16_t a = vld1q_s8(x + i), b = vld1q_s8(rest + i);
            int16x8_t u = vaddl_s8(vget_low_s8(a), vget_low_s8(b)), v = vaddl_high_s8(a, b);
            u = t == 2 ? vshlq_n_s16(u, 1) : vaddq_s16(vshlq_n_s16(u, 1), u);
            v = t == 2 ? vshlq_n_s16(v, 1) : vaddq_s16(vshlq_n_s16(v, 1), v);
            const uint8x16_t lo = vuzp1q_u8(vreinterpretq_u8_s16(u), vreinterpretq_u8_s16(v)), hi = vuzp2q_u8(vreinterpretq_u8_s16(u), vreinterpretq_u8_s16(v));
            // Words of 4 bytes, bit p of byte i -> bit i of byte p: with a multiplication-free transposition of 8x8 bits: rows lo[4], hi[4].
            const uint8x16_t w0 = vreinterpretq_u8_u32(vzip1q_u32(vreinterpretq_u32_u8(lo), vreinterpretq_u32_u8(hi))), w1 = vreinterpretq_u8_u32(vzip2q_u32(vreinterpretq_u32_u8(lo), vreinterpretq_u32_u8(hi)));
            const auto turn = [](uint8x16_t m) { // each half: 8 rows of 8 bits, transposed
                uint64x2_t z = vreinterpretq_u64_u8(m);
                uint64x2_t s = vandq_u64(veorq_u64(z, vshrq_n_u64(z, 7)), vdupq_n_u64(0x00AA00AA00AA00AAull)); z = veorq_u64(z, veorq_u64(s, vshlq_n_u64(s, 7)));
                s = vandq_u64(veorq_u64(z, vshrq_n_u64(z, 14)), vdupq_n_u64(0x0000CCCC0000CCCCull)); z = veorq_u64(z, veorq_u64(s, vshlq_n_u64(s, 14)));
                s = vandq_u64(veorq_u64(z, vshrq_n_u64(z, 28)), vdupq_n_u64(0x00000000F0F0F0F0ull)); return veorq_u64(z, veorq_u64(s, vshlq_n_u64(s, 28)));
            };
            vst1q_u64(out + i / 4, turn(w0));
            vst1q_u64(out + i / 4 + 2, turn(w1));
        }
        out[k / 4] = 0;
        out += k / 4 + 1;
    }
}
void gather(const Planes& w, int bundle, const uint64_t* x, uint32_t* in) {
    const uint16_t* l = w.list.data() + size_t(bundle) * size_t(w.sets) * 8;
    for (int i = 0; i < w.sets; i++, l += 8)
        for (int t = 0; t < 2; t++, in += 16) {
            const uint64_t* y = x + (t ? w.k / 4 + 1 : 0);
            const uint8x16_t a = vreinterpretq_u8_u64(vcombine_u64(vld1_u64(y + l[0]), vld1_u64(y + l[2]))), b = vreinterpretq_u8_u64(vcombine_u64(vld1_u64(y + l[1]), vld1_u64(y + l[3]))),
                             c = vreinterpretq_u8_u64(vcombine_u64(vld1_u64(y + l[4]), vld1_u64(y + l[6]))), d = vreinterpretq_u8_u64(vcombine_u64(vld1_u64(y + l[5]), vld1_u64(y + l[7])));
            const uint8x16_t la = vsliq_n_u8(a, b, 4), ha = vsriq_n_u8(b, a, 4), lc = vsliq_n_u8(c, d, 4), hc = vsriq_n_u8(d, c, 4);
            const uint16x8_t u = vreinterpretq_u16_u8(vzip1q_u8(la, lc)), v = vreinterpretq_u16_u8(vzip2q_u8(la, lc)), s = vreinterpretq_u16_u8(vzip1q_u8(ha, hc)), r = vreinterpretq_u16_u8(vzip2q_u8(ha, hc));
            vst1q_u32(in, vreinterpretq_u32_u16(vzip1q_u16(u, v)));
            vst1q_u32(in + 4, vreinterpretq_u32_u16(vzip2q_u16(u, v)));
            vst1q_u32(in + 8, vreinterpretq_u32_u16(vzip1q_u16(s, r)));
            vst1q_u32(in + 12, vreinterpretq_u32_u16(vzip2q_u16(s, r)));
        }
}
namespace {
#define P32 svptrue_b32()
alignas(64) constexpr uint32_t BACK[16] = {15, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}, ON[16] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0},
                           TWO[16] = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0, 1};
alignas(64) constexpr uint32_t UP[6][16] = {{99, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}, {99, 99, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13}, {99, 99, 99, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12},
                                             {99, 99, 99, 99, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11}, {99, 99, 99, 99, 99, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, {99, 99, 99, 99, 99, 99, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9}};
#define INLINE inline __attribute__((always_inline))
#define PUT(T, W, Y) svbmopa_za32_u32_m(T, P32, P32, Y, W)
#define BOTH(F, E, O, Y) { if (F) { PUT(2, E, Y); PUT(3, O, Y); } else { PUT(0, E, Y); PUT(1, O, Y); } }
template <int B, bool WHOLE, bool HOLES, int F>
INLINE void one(const uint8_t* w, const uint32_t* in, const uint32_t* three, const uint32_t* some, svuint32_t back, svuint32_t on, svuint32_t two, svuint32_t s1, svuint32_t s2, svuint32_t s3, svuint32_t s4, svuint32_t s5) __arm_streaming __arm_inout("za") {
    const svcount_t c = svptrue_c32();
    constexpr int HAVE = WHOLE ? B : B - 1;
#ifndef NOPF
    for (int z = 0; z < HAVE; z++) __asm__ volatile("prfm " WAY ", [%0]" :: "r"(w + FARTHER + 128 * z));
#endif
    const uint32_t* v = reinterpret_cast<const uint32_t*>(w);
#ifdef NOIN
    svuint32_t y = sveor_x(P32, back, svdup_u32(*three));
#elif defined(NOMASK)
    const svuint32x2_t x = svld1_u32_x2(c, in);
    svuint32_t y = sveor_x(P32, svget2(x, 1), svget2(x, 0));
#elif defined(NOTHING)
    svuint32_t y = back;
#else
    const svuint32x2_t x = svld1_u32_x2(c, in);
    svuint32_t y = svbsl(svget2(x, 1), svget2(x, 0), svdup_u32(*three));
#endif
    if constexpr (HOLES) y = svand_x(P32, y, svdup_u32(*some));
    const svuint32x2_t a = svld1_u32_x2(c, v);
    const svuint32_t e = svget2(a, 0), o = svget2(a, 1);
    BOTH(F, e, o, y)
    if constexpr (B > 1) {
        const svuint32_t y1 = svtbl(y, s1);
        if constexpr (WHOLE) { const svuint32x2_t d = svld1_u32_x2(c, v + 32); BOTH(!F, svget2(d, 0), svget2(d, 1), y1) }
        else {
            const svuint32_t near = svtbl(o, on), f = sveor3(svtbl(o, back), svtbl(e, on), near), h = sveor3(e, near, svtbl(e, two));
            if constexpr (B == 2) { BOTH(!F, svnot_x(P32, f), svnot_x(P32, h), y1) } else BOTH(!F, f, h, y1)
        }
    }
#define PLANE(N, S, G) if constexpr (B > N) { const svuint32x2_t d = svld1_u32_x2(c, v + 32 * (WHOLE ? N : N - 1)); const svuint32_t z = svtbl(y, S); BOTH(G, svget2(d, 0), svget2(d, 1), z) }
    PLANE(2, s2, F) PLANE(3, s3, !F) PLANE(4, s4, F) PLANE(5, s5, !F)
#undef PLANE
}
// Tiles 0 and 2 have the even places, 1 and 3 the odd ones: row p of both together times 2^p.
INLINE svint32_t sum(int part, svint16_t p0, svint16_t p1, svint16_t p2, svint16_t p3) __arm_streaming __arm_inout("za") {
    svint32_t s = svdup_s32(0), r = svdup_s32(0);
#define FOUR(N, C) { const svuint32x4_t a = part ? svread_hor_za32_u32_vg4(1, N) : svread_hor_za32_u32_vg4(0, N), b = part ? svread_hor_za32_u32_vg4(3, N) : svread_hor_za32_u32_vg4(2, N); \
        s = svdot_lane_s32_s16(s, svreinterpret_s16(svsli(svget4(a, 0), svget4(b, 0), 16)), C, 0); r = svdot_lane_s32_s16(r, svreinterpret_s16(svsli(svget4(a, 1), svget4(b, 1), 16)), C, 1); \
        s = svdot_lane_s32_s16(s, svreinterpret_s16(svsli(svget4(a, 2), svget4(b, 2), 16)), C, 2); r = svdot_lane_s32_s16(r, svreinterpret_s16(svsli(svget4(a, 3), svget4(b, 3), 16)), C, 3); }
    FOUR(0, p0) FOUR(4, p1) FOUR(8, p2) FOUR(12, p3)
#undef FOUR
    return svadd_x(P32, s, r);
}
// The planes from 6 on. At most 7, and there is room for shifts up to 5: the last one counts twice.
template <int H, bool HOLES, int F>
INLINE void other(const uint8_t* w, const uint32_t* in, const uint32_t* three, const uint32_t* some, svuint32_t s1, svuint32_t s2, svuint32_t s3, svuint32_t s4, svuint32_t s5) __arm_streaming __arm_inout("za") {
    const svcount_t c = svptrue_c32();
    for (int z = 0; z < H; z++) __asm__ volatile("prfm " WAY ", [%0]" :: "r"(w + FARTHER + 128 * z));
    const uint32_t* v = reinterpret_cast<const uint32_t*>(w);
    const svuint32x2_t x = svld1_u32_x2(c, in);
    svuint32_t y = svbsl(svget2(x, 1), svget2(x, 0), svdup_u32(*three));
    if constexpr (HOLES) y = svand_x(P32, y, svdup_u32(*some));
#define PLANE(N, S, G) if constexpr (H > N) { const svuint32x2_t d = svld1_u32_x2(c, v + 32 * N); const svuint32_t z = S; BOTH(G, svget2(d, 0), svget2(d, 1), z) if constexpr (N == 6) BOTH(!G, svget2(d, 0), svget2(d, 1), z) }
    PLANE(0, y, F) PLANE(1, svtbl(y, s1), !F) PLANE(2, svtbl(y, s2), F) PLANE(3, svtbl(y, s3), !F) PLANE(4, svtbl(y, s4), F) PLANE(5, svtbl(y, s5), !F) PLANE(6, svtbl(y, s5), F)
#undef PLANE
}
template <bool WHOLE>
__arm_locally_streaming __arm_new("za") void many(const Planes& t, int from, int to, int n, const uint32_t* room, int32_t* const* out) {
    const svuint32_t back = svld1(P32, BACK), on = svld1(P32, ON), two = svld1(P32, TWO), s1 = svld1(P32, UP[0]), s2 = svld1(P32, UP[1]), s3 = svld1(P32, UP[2]), s4 = svld1(P32, UP[3]), s5 = svld1(P32, UP[4]);
    const size_t each = size_t(t.sets) * 32, all = size_t((to - from + SHARE - 1) / SHARE) * each;
    for (int q = from; q < to; q++) {
        const Panel& a = t.panel[size_t(q)];
        for (int r = 0; r < n; r++) {
            const uint32_t *three = t.mask.data() + a.three, *some = t.mask.data() + a.some;
            const uint16_t* set = t.set.data() + a.set;
            const uint32_t* in = room + size_t(r) * all + size_t((q - from) / SHARE) * each;
            const uint8_t* w = t.data + size_t(a.data) * 128;
            svzero_za();
            int sets = 0;
#define SOME(B, H) if (int m = a.count[B]) { sets += m; constexpr size_t STEP = 128 * (WHOLE ? B : B - 1); for (; m >= 2; m -= 2, w += 2 * STEP, set += 2, three += 2, some += 2) { one<B, WHOLE, H, 0>(w, in + 32 * set[0], three, some, back, on, two, s1, s2, s3, s4, s5); \
                    one<B, WHOLE, H, 1>(w + STEP, in + 32 * set[1], three + 1, some + 1, back, on, two, s1, s2, s3, s4, s5); } \
                if (m) { one<B, WHOLE, H, 0>(w, in + 32 * set[0], three, some, back, on, two, s1, s2, s3, s4, s5); w += STEP; set++; three++; some++; } }
            if (a.some) { if constexpr (WHOLE) { SOME(1, true) } SOME(2, true) SOME(3, true) SOME(4, true) SOME(5, true) SOME(6, true) }
            else { if constexpr (WHOLE) { SOME(1, false) } SOME(2, false) SOME(3, false) SOME(4, false) SOME(5, false) SOME(6, false) }
#undef SOME
            const svint16_t p0 = svdupq_n_s16(1, 1, 2, 2, 4, 4, 8, 8), p1 = svdupq_n_s16(16, 16, 32, 32, 64, 64, 128, 128), p2 = svdupq_n_s16(256, 256, 512, 512, 1024, 1024, 2048, 2048), p3 = svdupq_n_s16(4096, 4096, 8192, 8192, 16384, 16384, -32768, -32768);
            svint32_t e = svadd_x(P32, sum(0, p0, p1, p2, p3), svld1(P32, a.fix)), o = svadd_x(P32, sum(1, p0, p1, p2, p3), svld1(P32, a.fix + 16));
            int more = 0;
            for (int j = 1; j <= MOST - LOW; j++) more += a.more[j];
            if (more) {
                set -= more, three -= more, some -= more;
                svzero_za();
#define SOME(B, H) if (int m = a.more[B]) { constexpr size_t STEP = 128 * B; for (; m >= 2; m -= 2, w += 2 * STEP, set += 2, three += 2, some += 2) { other<B, H, 0>(w, in + 32 * set[0], three, some, s1, s2, s3, s4, s5); \
                    other<B, H, 1>(w + STEP, in + 32 * set[1], three + 1, some + 1, s1, s2, s3, s4, s5); } \
                if (m) { other<B, H, 0>(w, in + 32 * set[0], three, some, s1, s2, s3, s4, s5); w += STEP; set++; three++; some++; } }
                if (a.some) { SOME(1, true) SOME(2, true) SOME(3, true) SOME(4, true) SOME(5, true) SOME(6, true) SOME(7, true) }
                else { SOME(1, false) SOME(2, false) SOME(3, false) SOME(4, false) SOME(5, false) SOME(6, false) SOME(7, false) }
#undef SOME
                e = svadd_x(P32, e, svlsl_x(P32, sum(0, p0, p1, p2, p3), LOW)), o = svadd_x(P32, o, svlsl_x(P32, sum(1, p0, p1, p2, p3), LOW));
            }
            svst1(P32, out[r] + 32 * (q - from), e);
            svst1(P32, out[r] + 32 * (q - from) + 16, o);
        }
    }
}
} // namespace
void inner(const Planes& t, int from, int to, int n, const uint32_t* room, int32_t* const* out) { (t.whole ? many<true> : many<false>)(t, from, to, n, room, out); }
void dot(const Planes& t, int from, int to, int n, const uint64_t* const* x, uint32_t* room, int32_t* const* out) {
    uint32_t* o = room;
    for (int r = 0; r < n; r++)
        for (int b = from / SHARE; b * SHARE < to; b++, o += size_t(t.sets) * 32) gather(t, b, x[r], o);
    inner(t, from, to, n, room, out);
    for (int r = 0; r < n; r++)
        for (int q = 0; q < to - from; q++) { // place i of the circle: lane i%8, its column i/8
            int32_t* const p = out[r] + 32 * q;
            const int32x4x4_t e = {vld1q_s32(p), vld1q_s32(p + 4), vld1q_s32(p + 8), vld1q_s32(p + 12)}, f = {vld1q_s32(p + 16), vld1q_s32(p + 20), vld1q_s32(p + 24), vld1q_s32(p + 28)};
            // Column i/8 = c, lane i%8 = l: even l from e[c][l/2], odd l from f[c][l/2]. Wanted: out[4*l + c].
            const auto four = [](const int32x4x4_t& m) { const int32x4_t a = vzip1q_s32(m.val[0], m.val[2]), b = vzip2q_s32(m.val[0], m.val[2]), c = vzip1q_s32(m.val[1], m.val[3]), d = vzip2q_s32(m.val[1], m.val[3]);
                return int32x4x4_t{vzip1q_s32(a, c), vzip2q_s32(a, c), vzip1q_s32(b, d), vzip2q_s32(b, d)}; };
            const int32x4x4_t g = four(e), h = four(f);
            for (int l = 0; l < 4; l++) { vst1q_s32(p + 8 * l, g.val[l]); vst1q_s32(p + 8 * l + 4, h.val[l]); }
        }
}
} // namespace pl
