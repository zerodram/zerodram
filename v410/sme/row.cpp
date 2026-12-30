// row MODE THREADS SECONDS [GB] [CLASS]: one row of inputs times weights of 4 bits that lie in memory, as in the experts of a single token.
// MODE: read (NEON only loads), neon (32 outputs side by side), sread (matrix unit only loads), sme (64 outputs side by side)
#include <arm_neon.h>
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
#include <sys/resource.h>
#include <libproc.h>
#include <unistd.h>
using std::size_t;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
constexpr size_t K = 2880;
alignas(64) static int8_t X[K];
alignas(64) static uint32_t LUT[16];
static int8_t VALUE[16] = {0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12};

static int64_t neon_read(const uint8_t* w, size_t n) {
    uint8x16_t s[8] = {};
    for (size_t i = 0; i < n; i += 128) for (int j = 0; j < 8; j++) s[j] = veorq_u8(s[j], vld1q_u8(w + i + j * 16));
    for (int j = 1; j < 8; j++) s[0] = veorq_u8(s[0], s[j]);
    return vaddvq_u8(s[0]);
}
// [32 outputs][4 inputs] in 64 bytes
static int64_t neon_row(const uint8_t* w, size_t n) {
    const int8x16_t t = vld1q_s8(VALUE);
    const uint8x16_t low = vdupq_n_u8(15);
    int64_t all = 0;
    for (size_t p = 0; p < n / (K * 16); p++) {
        int32x4_t s[8] = {};
        for (size_t g = 0; g < K / 4; g += 4) {
            const int8x16_t x = vld1q_s8(X + g * 4);
#define G(l) { \
            for (int j = 0; j < 4; j++) { \
                const uint8x16_t a = vld1q_u8(w + j * 16); \
                s[2 * j] = vdotq_laneq_s32(s[2 * j], vqtbl1q_s8(t, vandq_u8(a, low)), x, l); \
                s[2 * j + 1] = vdotq_laneq_s32(s[2 * j + 1], vqtbl1q_s8(t, vshrq_n_u8(a, 4)), x, l); \
            } \
            w += 64; }
            G(0) G(1) G(2) G(3)
#undef G
        }
        for (int j = 0; j < 8; j++) all += vaddvq_s32(s[j]);
    }
    return all;
}
__arm_locally_streaming static int64_t sme_read(const uint8_t* w, size_t n) {
    const svcount_t c = svptrue_c8();
    const svbool_t p = svptrue_b8();
    svuint8_t s = svdup_u8(0);
    for (size_t i = 0; i < n; i += 512) {
        const svuint8x4_t a = svld1_u8_x4(c, w + i), b = svld1_u8_x4(c, w + i + 256);
        s = sveor_x(p, s, svget4(a, 0));
        s = sveor_x(p, s, svget4(b, 3));
    }
    return svaddv(p, s);
}
// [64 outputs][4 inputs] in 128 bytes
__arm_locally_streaming __arm_new("za", "zt0") static int64_t sme_row(const uint8_t* w, size_t n) {
    const svcount_t c = svptrue_c8();
    const svbool_t p32 = svptrue_b32();
    svldr_zt(0, LUT);
    int64_t all = 0;
    for (size_t p = 0; p < n / (K * 32); p++) {
        svzero_za();
        for (size_t g = 0; g < K / 4; g += 4) {
            const svint8_t x = svld1rq_s8(svptrue_b8(), X + g * 4);
            const svuint8x4_t a = svld1_u8_x4(c, w), b = svld1_u8_x4(c, w + 256);
            w += 512;
#define G(l, u, v) { \
            const svint8x2_t e = svluti4_lane_zt_s8_x2(0, u, 0), f = svluti4_lane_zt_s8_x2(0, v, 0); \
            svdot_lane_za32_s8_vg1x4(l, svcreate4(svget2(e, 0), svget2(e, 1), svget2(f, 0), svget2(f, 1)), x, l); }
            G(0, svget4(a, 0), svget4(a, 1)) G(1, svget4(a, 2), svget4(a, 3)) G(2, svget4(b, 0), svget4(b, 1)) G(3, svget4(b, 2), svget4(b, 3))
#undef G
        }
        for (uint32_t l = 0; l < 4; l++) {
            const svint32x4_t r = svread_za32_s32_vg1x4(l);
            all += svaddv(p32, svget4(r, 0)) + svaddv(p32, svget4(r, 1)) + svaddv(p32, svget4(r, 2)) + svaddv(p32, svget4(r, 3));
        }
    }
    return all;
}
static double joules() { rusage_info_v6 r; return proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t*)&r) ? 0 : r.ri_energy_nj * 1e-9; }
int main(int n, char** v) {
    const std::string mode = v[1];
    const int T = atoi(v[2]);
    const double seconds = atof(v[3]), gb = n > 4 ? atof(v[4]) : 1.2;
    const std::string cls = n > 5 ? v[5] : "high";
    const size_t unit = K * 32 * 8, bytes = size_t(gb * 1e9) / unit / size_t(T) * unit * size_t(T);
    uint8_t* const w = static_cast<uint8_t*>(mmap(nullptr, bytes, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0));
    uint64_t s = 88172645463325252ull;
    for (size_t i = 0; i < bytes / 8; i++) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; reinterpret_cast<uint64_t*>(w)[i] = s; }
    for (size_t i = 0; i < K; i++) X[i] = int8_t(int(i * 37 % 201) - 100);
    for (int i = 0; i < 16; i++) LUT[i] = uint8_t(VALUE[i]);
    const auto f = mode == "read" ? neon_read : mode == "neon" ? neon_row : mode == "sread" ? sme_read : sme_row;
    std::atomic<int> passes{0};
    std::atomic<int64_t> total{0};
    std::atomic<bool> stop{false};
    const double t0 = now(), e0 = joules();
    std::vector<std::thread> crew;
    std::atomic<int> gate{0};
    std::atomic<int> round{0};
    // All threads do a part of each pass and wait for each other at its end, as the engine does.
    for (int t = 0; t < T; t++) crew.emplace_back([&, t] {
        pthread_set_qos_class_self_np(cls == "high" ? QOS_CLASS_USER_INTERACTIVE : cls == "low" ? QOS_CLASS_UTILITY : QOS_CLASS_BACKGROUND, 0);
        const size_t part = bytes / size_t(T);
        for (int r = 0; !stop; r++) {
            total += f(w + part * size_t(t), part);
            if (gate.fetch_add(1) == T - 1) { gate = 0; passes++; if (now() - t0 > seconds) stop = true; round = r + 1; }
            else while (round.load() <= r) { __asm__ volatile("yield"); }
        }
    });
    for (auto& c : crew) c.join();
    const double t = now() - t0;
    printf("%s %d %s: %.2f passes/s, %.2f ms, %.1f GB/s, the process %.3f J a pass, sum %lld\n", mode.c_str(), T, cls.c_str(), passes / t, t / passes * 1e3, bytes * 1e-9 * passes / t, (joules() - e0) / passes, (long long)total.load());
}
