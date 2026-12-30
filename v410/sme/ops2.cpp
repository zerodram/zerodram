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

TEST(four, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n bmopa za1.s, p0/m, p0/m, z2.s, z3.s\n bmopa za2.s, p0/m, p0/m, z4.s, z5.s\n bmopa za3.s, p0/m, p0/m, z6.s, z7.s\n")
TEST(two, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n bmopa za1.s, p0/m, p0/m, z2.s, z3.s\n bmopa za0.s, p0/m, p0/m, z4.s, z5.s\n bmopa za1.s, p0/m, p0/m, z6.s, z7.s\n")
TEST(same, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n bmopa za0.s, p0/m, p0/m, z2.s, z3.s\n bmopa za0.s, p0/m, p0/m, z4.s, z5.s\n bmopa za0.s, p0/m, p0/m, z6.s, z7.s\n")
TEST(withtbl, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n tbl z10.s, {z20.s}, z21.s\n bmopa za1.s, p0/m, p0/m, z2.s, z3.s\n tbl z11.s, {z22.s}, z21.s\n bmopa za2.s, p0/m, p0/m, z4.s, z5.s\n tbl z12.s, {z23.s}, z21.s\n bmopa za3.s, p0/m, p0/m, z6.s, z7.s\n tbl z13.s, {z24.s}, z21.s\n")
TEST(withld, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n ld1b {z10.b-z11.b}, pn8/z, [x9]\n bmopa za1.s, p0/m, p0/m, z2.s, z3.s\n ld1b {z12.b-z13.b}, pn8/z, [x9, #2, mul vl]\n bmopa za2.s, p0/m, p0/m, z4.s, z5.s\n ld1b {z14.b-z15.b}, pn8/z, [x9, #4, mul vl]\n bmopa za3.s, p0/m, p0/m, z6.s, z7.s\n ld1b {z16.b-z17.b}, pn8/z, [x9, #6, mul vl]\n")
TEST(all3, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n ld1b {z10.b-z11.b}, pn8/z, [x9]\n tbl z18.s, {z20.s}, z21.s\n bmopa za1.s, p0/m, p0/m, z2.s, z3.s\n ld1b {z12.b-z13.b}, pn8/z, [x9, #2, mul vl]\n tbl z19.s, {z22.s}, z21.s\n bmopa za2.s, p0/m, p0/m, z4.s, z5.s\n tbl z26.s, {z23.s}, z21.s\n bmopa za3.s, p0/m, p0/m, z6.s, z7.s\n tbl z27.s, {z24.s}, z21.s\n")
TEST(tblchain, 4, "tbl z0.s, {z0.s}, z21.s\n tbl z0.s, {z0.s}, z21.s\n tbl z0.s, {z0.s}, z21.s\n tbl z0.s, {z0.s}, z21.s\n")
TEST(extchain, 4, "ext z0.b, z0.b, z20.b, #60\n ext z0.b, z0.b, z20.b, #60\n ext z0.b, z0.b, z20.b, #60\n ext z0.b, z0.b, z20.b, #60\n")
TEST(eorchain, 4, "eor z0.d, z0.d, z20.d\n eor z0.d, z0.d, z20.d\n eor z0.d, z0.d, z20.d\n eor z0.d, z0.d, z20.d\n")
TEST(two2, 4, "tbl z0.s, {z20.s}, z21.s\n eor3 z1.d, z1.d, z20.d, z21.d\n tbl z2.s, {z20.s}, z21.s\n eor3 z3.d, z3.d, z20.d, z21.d\n")
TEST(rows4, 4, "mova {z0.s-z3.s}, za0h.s[w12, 0:3]\n mova {z4.s-z7.s}, za1h.s[w12, 0:3]\n mova {z8.s-z11.s}, za2h.s[w12, 0:3]\n mova {z12.s-z15.s}, za3h.s[w12, 0:3]\n")
TEST(rows1, 4, "mova z0.s, p0/m, za0h.s[w12, 0]\n mova z4.s, p0/m, za1h.s[w12, 1]\n mova z8.s, p0/m, za2h.s[w12, 2]\n mova z12.s, p0/m, za3h.s[w12, 3]\n")
TEST(cols4, 4, "mova {z0.s-z3.s}, za0v.s[w12, 0:3]\n mova {z4.s-z7.s}, za1v.s[w12, 0:3]\n mova {z8.s-z11.s}, za2v.s[w12, 0:3]\n mova {z12.s-z15.s}, za3v.s[w12, 0:3]\n")
TEST(mla, 4, "mla z0.s, p0/m, z20.s, z21.s\n mla z1.s, p0/m, z20.s, z21.s\n mla z2.s, p0/m, z20.s, z21.s\n mla z3.s, p0/m, z20.s, z21.s\n")
TEST(ldrow, 4, "ldr za[w12, 0], [x9]\n ldr za[w12, 1], [x9, #1, mul vl]\n ldr za[w12, 2], [x9, #2, mul vl]\n ldr za[w12, 3], [x9, #3, mul vl]\n")
TEST(strow, 4, "str za[w12, 0], [x9]\n str za[w12, 1], [x9, #1, mul vl]\n str za[w12, 2], [x9, #2, mul vl]\n str za[w12, 3], [x9, #3, mul vl]\n")
TEST(zero4, 4, "zero {za}\n zero {za}\n zero {za}\n zero {za}\n")
TEST(zero1, 4, "zero {za0.s}\n zero {za1.s}\n zero {za2.s}\n zero {za3.s}\n")
int main() {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    struct { const char* n; void (*f)(long); int each; } all[] = {{"bmopa 4 tiles", four, 4}, {"bmopa 2 tiles", two, 4}, {"bmopa 1 tile", same, 4}, {"bmopa + tbl", withtbl, 8}, {"bmopa + ld x2", withld, 8}, {"bmopa, tbl, ld/2", all3, 10}, {"tbl chain", tblchain, 4}, {"ext chain", extchain, 4}, {"eor chain", eorchain, 4}, {"tbl + eor3", two2, 4}, {"mova rows x4", rows4, 4}, {"mova rows x1", rows1, 4}, {"mova columns x4", cols4, 4}, {"mla", mla, 4}, {"ldr za", ldrow, 4}, {"str za", strow, 4}, {"zero za", zero4, 4}, {"zero one tile", zero1, 4}};
    for (int j = 0; j < 40; j++) all[3].f(1000000);
    for (auto& a : all) {
        a.f(200000);
        double best = 1e9;
        for (int i = 0; i < 3; i++) { const double t = now(); a.f(1000000); best = std::min(best, now() - t); }
        printf("%-18s %.2f in a ns\n", a.n, a.each * 1e6 / best / 1e9);
    }
}
