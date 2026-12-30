// How many of these instructions does the matrix unit do in a nanosecond?
#include <arm_sme.h>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <pthread.h>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
alignas(256) static uint8_t DATA[1 << 16];
alignas(64) static uint32_t LUT[16];
#define REP4(x) x x x x
#define REP16(x) REP4(x) REP4(x) REP4(x) REP4(x)
// Raw assembler, so that nothing is moved or left out. The registers do not depend on each other if they need not.
#define TEST(NAME, COUNT, BODY) \
__arm_locally_streaming __arm_new("za", "zt0") __attribute__((noinline)) static void NAME(long n) { \
    svldr_zt(0, LUT); svzero_za(); \
    const uint8_t* p = DATA; \
    __asm__ volatile("ptrue pn8.b\n ptrue p0.b\n mov w8, #0\n mov w12, #0\n mov x9, %1\n 1:\n" BODY "subs %0, %0, #1\n b.ne 1b\n" : "+r"(n), "+r"(p) :: "x8", "x9", "x10", "x11", "x12", "x13", "p0", "p8", "cc", "memory", \
        "z0","z1","z2","z3","z4","z5","z6","z7","z8","z9","z10","z11","z12","z13","z14","z15","z16","z17","z18","z19","z20","z21","z22","z23","z24","z25","z26","z27","z28","z29","z30","z31"); }


TEST(same, 12, "ld1w {z0.s-z1.s}, pn8/z, [x9, #0, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z0.s\n bmopa za1.s, p0/m, p0/m, z20.s, z1.s\n ld1w {z0.s-z1.s}, pn8/z, [x9, #2, mul vl]\n bmopa za2.s, p0/m, p0/m, z20.s, z0.s\n bmopa za3.s, p0/m, p0/m, z20.s, z1.s\n ld1w {z0.s-z1.s}, pn8/z, [x9, #4, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z0.s\n bmopa za1.s, p0/m, p0/m, z20.s, z1.s\n ld1w {z0.s-z1.s}, pn8/z, [x9, #6, mul vl]\n bmopa za2.s, p0/m, p0/m, z20.s, z0.s\n bmopa za3.s, p0/m, p0/m, z20.s, z1.s\n ")
TEST(diff, 12, "ld1w {z0.s-z1.s}, pn8/z, [x9, #0, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z0.s\n bmopa za1.s, p0/m, p0/m, z20.s, z1.s\n ld1w {z2.s-z3.s}, pn8/z, [x9, #2, mul vl]\n bmopa za2.s, p0/m, p0/m, z20.s, z2.s\n bmopa za3.s, p0/m, p0/m, z20.s, z3.s\n ld1w {z4.s-z5.s}, pn8/z, [x9, #4, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z4.s\n bmopa za1.s, p0/m, p0/m, z20.s, z5.s\n ld1w {z6.s-z7.s}, pn8/z, [x9, #6, mul vl]\n bmopa za2.s, p0/m, p0/m, z20.s, z6.s\n bmopa za3.s, p0/m, p0/m, z20.s, z7.s\n ")
TEST(first, 12, "ld1w {z0.s-z1.s}, pn8/z, [x9, #0, mul vl]\n ld1w {z2.s-z3.s}, pn8/z, [x9, #2, mul vl]\n ld1w {z4.s-z5.s}, pn8/z, [x9, #4, mul vl]\n ld1w {z6.s-z7.s}, pn8/z, [x9, #6, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z0.s\n bmopa za1.s, p0/m, p0/m, z20.s, z1.s\n bmopa za2.s, p0/m, p0/m, z20.s, z2.s\n bmopa za3.s, p0/m, p0/m, z20.s, z3.s\n bmopa za0.s, p0/m, p0/m, z20.s, z4.s\n bmopa za1.s, p0/m, p0/m, z20.s, z5.s\n bmopa za2.s, p0/m, p0/m, z20.s, z6.s\n bmopa za3.s, p0/m, p0/m, z20.s, z7.s\n ")
TEST(two, 24, "ld1w {z0.s-z1.s}, pn8/z, [x9, #0, mul vl]\n ld1w {z2.s-z3.s}, pn8/z, [x9, #2, mul vl]\n ld1w {z4.s-z5.s}, pn8/z, [x9, #4, mul vl]\n ld1w {z6.s-z7.s}, pn8/z, [x9, #6, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z8.s\n bmopa za1.s, p0/m, p0/m, z20.s, z9.s\n bmopa za2.s, p0/m, p0/m, z20.s, z10.s\n bmopa za3.s, p0/m, p0/m, z20.s, z11.s\n bmopa za0.s, p0/m, p0/m, z20.s, z12.s\n bmopa za1.s, p0/m, p0/m, z20.s, z13.s\n bmopa za2.s, p0/m, p0/m, z20.s, z14.s\n bmopa za3.s, p0/m, p0/m, z20.s, z15.s\n ld1w {z8.s-z9.s}, pn8/z, [x9, #0, mul vl]\n ld1w {z10.s-z11.s}, pn8/z, [x9, #2, mul vl]\n ld1w {z12.s-z13.s}, pn8/z, [x9, #4, mul vl]\n ld1w {z14.s-z15.s}, pn8/z, [x9, #6, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z0.s\n bmopa za1.s, p0/m, p0/m, z20.s, z1.s\n bmopa za2.s, p0/m, p0/m, z20.s, z2.s\n bmopa za3.s, p0/m, p0/m, z20.s, z3.s\n bmopa za0.s, p0/m, p0/m, z20.s, z4.s\n bmopa za1.s, p0/m, p0/m, z20.s, z5.s\n bmopa za2.s, p0/m, p0/m, z20.s, z6.s\n bmopa za3.s, p0/m, p0/m, z20.s, z7.s\n ")
TEST(tb, 8, "tbl z10.s, {z20.s}, z21.s\n bmopa za0.s, p0/m, p0/m, z10.s, z24.s\n tbl z11.s, {z20.s}, z21.s\n bmopa za1.s, p0/m, p0/m, z11.s, z24.s\n tbl z12.s, {z20.s}, z21.s\n bmopa za2.s, p0/m, p0/m, z12.s, z24.s\n tbl z13.s, {z20.s}, z21.s\n bmopa za3.s, p0/m, p0/m, z13.s, z24.s\n ")
TEST(tb0, 8, "tbl z10.s, {z20.s}, z21.s\n bmopa za0.s, p0/m, p0/m, z10.s, z24.s\n tbl z10.s, {z20.s}, z21.s\n bmopa za1.s, p0/m, p0/m, z10.s, z24.s\n tbl z10.s, {z20.s}, z21.s\n bmopa za2.s, p0/m, p0/m, z10.s, z24.s\n tbl z10.s, {z20.s}, z21.s\n bmopa za3.s, p0/m, p0/m, z10.s, z24.s\n ")
TEST(tb2, 12, "tbl z10.s, {z20.s}, z21.s\n bmopa za0.s, p0/m, p0/m, z10.s, z24.s\n bmopa za1.s, p0/m, p0/m, z10.s, z25.s\n tbl z11.s, {z20.s}, z21.s\n bmopa za2.s, p0/m, p0/m, z11.s, z24.s\n bmopa za3.s, p0/m, p0/m, z11.s, z25.s\n tbl z12.s, {z20.s}, z21.s\n bmopa za0.s, p0/m, p0/m, z12.s, z24.s\n bmopa za1.s, p0/m, p0/m, z12.s, z25.s\n tbl z13.s, {z20.s}, z21.s\n bmopa za2.s, p0/m, p0/m, z13.s, z24.s\n bmopa za3.s, p0/m, p0/m, z13.s, z25.s\n ")
TEST(strided, 12, "ld1w {z0.s, z8.s}, pn8/z, [x9, #0, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z0.s\n bmopa za1.s, p0/m, p0/m, z20.s, z8.s\n ld1w {z0.s, z8.s}, pn8/z, [x9, #2, mul vl]\n bmopa za2.s, p0/m, p0/m, z20.s, z0.s\n bmopa za3.s, p0/m, p0/m, z20.s, z8.s\n ld1w {z0.s, z8.s}, pn8/z, [x9, #4, mul vl]\n bmopa za0.s, p0/m, p0/m, z20.s, z0.s\n bmopa za1.s, p0/m, p0/m, z20.s, z8.s\n ld1w {z0.s, z8.s}, pn8/z, [x9, #6, mul vl]\n bmopa za2.s, p0/m, p0/m, z20.s, z0.s\n bmopa za3.s, p0/m, p0/m, z20.s, z8.s\n ")
TEST(warm, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n bmopa za1.s, p0/m, p0/m, z2.s, z3.s\n bmopa za2.s, p0/m, p0/m, z4.s, z5.s\n bmopa za3.s, p0/m, p0/m, z6.s, z7.s\n ")
int main() {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    struct { const char* n; void (*f)(long); int each; } all[] = {{"warm", warm, 4}, {"the same registers", same, 12}, {"others", diff, 12}, {"loads first", first, 12}, {"loads of the next", two, 24}, {"tbl, bmopa", tb, 8}, {"the same register", tb0, 8}, {"tbl, 2 bmopa", tb2, 12}, {"strided", strided, 12}};
    for (int j = 0; j < 40; j++) all[0].f(1000000);
    for (auto& a : all) {
        a.f(200000);
        double best = 1e9;
        for (int i = 0; i < 3; i++) { const double t = now(); a.f(1000000); best = std::min(best, now() - t); }
        printf("%-20s %.2f in a ns, a turn %.2f ns\n", a.n, a.each * 1e6 / best / 1e9, best / 1e6 * 1e9);
    }
}
