// bits MODE THREADS SECONDS GB [CLASS]: one row of inputs times weights of B bits that lie as planes of bits, multiplied by bmopa.
// MODE: b2 b3 b4 b5 with a trellis (B-1 planes in memory), j2 j3 j4 all planes in memory.
#include <arm_sme.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>
#include <pthread.h>
#include <sys/mman.h>
#include <unistd.h>
using std::size_t;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
#ifndef AHEAD
#define AHEAD 8192
#endif
#ifndef WAY
#define WAY "pldl2keep"
#endif
constexpr size_t K = 2048, SETS = K / 32;
alignas(128) static uint32_t PLANES[SETS][5][16]; // the inputs times 2^p in 16 planes, for every 32 of them
// A panel has 32 columns, each set two registers for every plane.
template <int B, bool TRELLIS>
__arm_locally_streaming __arm_new("za") static int64_t row(const uint8_t* w, size_t n) {
    const svbool_t p = svptrue_b32();
    constexpr int HAVE = TRELLIS ? B - 1 : B;
    int64_t all = 0;
    const svcount_t c = svptrue_c32();
    for (size_t q = 0; q < n / (SETS * 128 * HAVE); q++) {
        svzero_za();
#define SET(T, s) { \
            const uint32_t* x = PLANES[s][0]; \
            for (int z = 0; z < 128 * HAVE; z += 128) __asm__ volatile("prfm " WAY ", [%0]" :: "r"(w + AHEAD + z)); \
            const svuint32x2_t a = svld1_u32_x2(c, reinterpret_cast<const uint32_t*>(w)); \
            const svuint32_t a0 = svget2(a, 0), a1 = svget2(a, 1); \
            svbmopa_za32_u32_m(T, p, p, a0, svld1(p, x)); \
            svbmopa_za32_u32_m(T + 1, p, p, a1, svld1(p, x)); \
            if constexpr (TRELLIS) { \
                const svuint32_t b0 = sveor3(svext(a1, a0, 15), svext(a0, a1, 2), svext(a0, a1, 3)), b1 = sveor3(svext(a0, a1, 15), svext(a1, a0, 2), svext(a1, a0, 3)); \
                svbmopa_za32_u32_m(T, p, p, b0, svld1(p, x + 16)); \
                svbmopa_za32_u32_m(T + 1, p, p, b1, svld1(p, x + 16)); \
            } \
            for (int i = 1; i < HAVE; i++) { \
                const svuint32x2_t d = svld1_u32_x2(c, reinterpret_cast<const uint32_t*>(w + 128 * i)); \
                const svuint32_t y = svld1(p, x + 16 * (i + (TRELLIS ? 1 : 0))); \
                svbmopa_za32_u32_m(T, p, p, svget2(d, 0), y); \
                svbmopa_za32_u32_m(T + 1, p, p, svget2(d, 1), y); \
            } \
            w += 128 * HAVE; }
        for (size_t s = 0; s < SETS; s += 2) { SET(0, s) SET(2, s + 1) }
#undef SET
        // out = the sum over the planes, times 2^j
        svint32_t o0 = svdup_s32(0), o1 = o0;
#define READ(T, o) { for (int j = 12; j >= 0; j -= 4) { const svint32x4_t v = svread_ver_za32_s32_vg4(T, uint32_t(j)); \
            o = svadd_x(p, svlsl_x(p, o, 1), svget4(v, 3)); o = svadd_x(p, svlsl_x(p, o, 1), svget4(v, 2)); \
            o = svadd_x(p, svlsl_x(p, o, 1), svget4(v, 1)); o = svadd_x(p, svlsl_x(p, o, 1), svget4(v, 0)); } }
        READ(0, o0) READ(1, o1)
        svint32_t o2 = svdup_s32(0), o3 = o2;
        READ(2, o2) READ(3, o3)
#undef READ
        all += svaddv(p, svadd_x(p, svadd_x(p, o0, o1), svadd_x(p, o2, o3)));
    }
    return all;
}
int main(int n, char** v) {
    const std::string mode = v[1];
    const int T = atoi(v[2]);
    const double seconds = atof(v[3]), gb = atof(v[4]);
    const std::string cls = n > 5 ? v[5] : "high";
    const size_t unit = SETS * 128 * 12, bytes = size_t(gb * 1e9) / unit / size_t(T) * unit * size_t(T);
    uint8_t* const w = static_cast<uint8_t*>(mmap(nullptr, bytes, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0));
    uint64_t s = 88172645463325252ull;
    for (size_t i = 0; i < bytes / 8; i++) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; reinterpret_cast<uint64_t*>(w)[i] = s; }
    for (auto& a : PLANES) for (auto& b : a) for (auto& c : b) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; c = uint32_t(s >> 7); }
    int64_t (*f)(const uint8_t*, size_t) = mode == "b2" ? row<2, true> : mode == "b3" ? row<3, true> : mode == "b4" ? row<4, true> : mode == "b5" ? row<5, true> : mode == "j2" ? row<2, false> : mode == "j3" ? row<3, false> : row<4, false>;
    std::atomic<int> passes{0}, gate{0}, round{0};
    std::atomic<int64_t> total{0};
    std::atomic<bool> stop{false};
    const double t0 = now();
    std::vector<std::thread> crew;
    for (int t = 0; t < T; t++) crew.emplace_back([&, t] {
        pthread_set_qos_class_self_np(cls == "high" ? QOS_CLASS_USER_INTERACTIVE : QOS_CLASS_BACKGROUND, 0);
        const size_t part = bytes / size_t(T);
        for (int r = 0; !stop; r++) {
            total += f(w + part * size_t(t), part);
            if (gate.fetch_add(1) == T - 1) { gate = 0; passes++; if (now() - t0 > seconds) stop = true; round = r + 1; }
            else while (round.load() <= r) { __asm__ volatile("yield"); }
        }
    });
    for (auto& c : crew) c.join();
    const double t = now() - t0;
    printf("%s %d %s: %.2f passes/s, %.3f ms, %.1f GB/s, sum %lld\n", mode.c_str(), T, cls.c_str(), passes / t, t / passes * 1e3, bytes * 1e-9 * passes / t, (long long)total.load());
}
