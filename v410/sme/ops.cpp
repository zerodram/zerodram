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
    __asm__ volatile("ptrue pn8.b\n ptrue p0.b\n mov w8, #0\n mov x9, %1\n 1:\n" BODY "subs %0, %0, #1\n b.ne 1b\n" : "+r"(n), "+r"(p) :: "x8", "x9", "x10", "x11", "x12", "x13", "p0", "p8", "cc", "memory", \
        "z0","z1","z2","z3","z4","z5","z6","z7","z8","z9","z10","z11","z12","z13","z14","z15","z16","z17","z18","z19","z20","z21","z22","z23","z24","z25","z26","z27","z28","z29","z30","z31"); }
TEST(ld1x4, 4, "ld1b {z0.b-z3.b}, pn8/z, [x9]\n ld1b {z4.b-z7.b}, pn8/z, [x9, #4, mul vl]\n ld1b {z8.b-z11.b}, pn8/z, [x9, #8, mul vl]\n ld1b {z12.b-z15.b}, pn8/z, [x9, #12, mul vl]\n")
TEST(ld1x2, 4, "ld1b {z0.b-z1.b}, pn8/z, [x9]\n ld1b {z4.b-z5.b}, pn8/z, [x9, #4, mul vl]\n ld1b {z8.b-z9.b}, pn8/z, [x9, #8, mul vl]\n ld1b {z12.b-z13.b}, pn8/z, [x9, #12, mul vl]\n")
TEST(ld1x1, 4, "ldr z0, [x9]\n ldr z1, [x9, #1, mul vl]\n ldr z2, [x9, #2, mul vl]\n ldr z3, [x9, #3, mul vl]\n")
TEST(ld1rw, 4, "ld1rw {z0.s}, p0/z, [x9]\n ld1rw {z1.s}, p0/z, [x9, #4]\n ld1rw {z2.s}, p0/z, [x9, #8]\n ld1rw {z3.s}, p0/z, [x9, #12]\n")
TEST(luti4b2, 4, "luti4 {z0.b-z1.b}, zt0, z20[0]\n luti4 {z2.b-z3.b}, zt0, z21[0]\n luti4 {z4.b-z5.b}, zt0, z22[0]\n luti4 {z6.b-z7.b}, zt0, z23[0]\n")
TEST(luti4b1, 4, "luti4 z0.b, zt0, z20[0]\n luti4 z1.b, zt0, z20[1]\n luti4 z2.b, zt0, z21[0]\n luti4 z3.b, zt0, z21[1]\n")
TEST(luti4h4, 4, "luti4 {z0.h-z3.h}, zt0, z20[0]\n luti4 {z4.h-z7.h}, zt0, z21[0]\n luti4 {z8.h-z11.h}, zt0, z22[0]\n luti4 {z12.h-z15.h}, zt0, z23[0]\n")
TEST(luti4s4, 4, "luti4 {z0.s-z3.s}, zt0, z20[0]\n luti4 {z4.s-z7.s}, zt0, z20[1]\n luti4 {z8.s-z11.s}, zt0, z21[0]\n luti4 {z12.s-z15.s}, zt0, z21[1]\n")
TEST(luti2b4, 4, "luti2 {z0.b-z3.b}, zt0, z20[0]\n luti2 {z4.b-z7.b}, zt0, z21[0]\n luti2 {z8.b-z11.b}, zt0, z22[0]\n luti2 {z12.b-z15.b}, zt0, z23[0]\n")
TEST(sdotl4, 4, "sdot za.s[w8, 0, vgx4], {z16.b-z19.b}, z0.b[0]\n sdot za.s[w8, 1, vgx4], {z20.b-z23.b}, z1.b[1]\n sdot za.s[w8, 2, vgx4], {z24.b-z27.b}, z2.b[2]\n sdot za.s[w8, 3, vgx4], {z28.b-z31.b}, z3.b[3]\n ")
TEST(sdotsame, 4, "sdot za.s[w8, 0, vgx4], {z16.b-z19.b}, z0.b[0]\n sdot za.s[w8, 0, vgx4], {z20.b-z23.b}, z1.b[1]\n sdot za.s[w8, 0, vgx4], {z24.b-z27.b}, z2.b[2]\n sdot za.s[w8, 0, vgx4], {z28.b-z31.b}, z3.b[3]\n ")
TEST(sdotm4, 4, "sdot za.s[w8, 0, vgx4], {z0.b-z3.b}, {z16.b-z19.b}\n sdot za.s[w8, 1, vgx4], {z4.b-z7.b}, {z20.b-z23.b}\n sdot za.s[w8, 2, vgx4], {z8.b-z11.b}, {z24.b-z27.b}\n sdot za.s[w8, 3, vgx4], {z12.b-z15.b}, {z28.b-z31.b}\n")
TEST(sdotl2, 4, "sdot za.s[w8, 0, vgx2], {z16.b-z17.b}, z0.b[0]\n sdot za.s[w8, 1, vgx2], {z18.b-z19.b}, z1.b[1]\n sdot za.s[w8, 2, vgx2], {z20.b-z21.b}, z2.b[2]\n sdot za.s[w8, 3, vgx2], {z22.b-z23.b}, z3.b[3]\n ")
TEST(sdotz, 4, "sdot z0.s, z16.b, z4.b[0]\n sdot z1.s, z17.b, z5.b[1]\n sdot z2.s, z18.b, z6.b[2]\n sdot z3.s, z19.b, z7.b[3]\n")
TEST(sdoth4, 4, "sdot za.s[w8, 0, vgx4], {z16.h-z19.h}, z0.h[0]\n sdot za.s[w8, 1, vgx4], {z20.h-z23.h}, z1.h[1]\n sdot za.s[w8, 2, vgx4], {z24.h-z27.h}, z2.h[2]\n sdot za.s[w8, 3, vgx4], {z28.h-z31.h}, z3.h[3]\n ")
TEST(uzp2, 4, "uzp {z0.b-z1.b}, z20.b, z21.b\n uzp {z2.b-z3.b}, z22.b, z23.b\n uzp {z4.b-z5.b}, z24.b, z25.b\n uzp {z6.b-z7.b}, z26.b, z27.b\n")
TEST(uzp4, 4, "uzp {z0.b-z3.b}, {z20.b-z23.b}\n uzp {z4.b-z7.b}, {z24.b-z27.b}\n uzp {z8.b-z11.b}, {z28.b-z31.b}\n uzp {z12.b-z15.b}, {z16.b-z19.b}\n")
TEST(uzp1, 4, "uzp1 z0.b, z20.b, z21.b\n uzp2 z1.b, z20.b, z21.b\n uzp1 z2.b, z22.b, z23.b\n uzp2 z3.b, z22.b, z23.b\n")
TEST(tbl, 4, "tbl z0.b, {z20.b}, z16.b\n tbl z1.b, {z21.b}, z17.b\n tbl z2.b, {z22.b}, z18.b\n tbl z3.b, {z23.b}, z19.b\n")
TEST(logic, 4, "eor3 z0.d, z0.d, z20.d, z21.d\n and z1.d, z22.d, z23.d\n lsr z2.b, z24.b, #4\n sli z3.b, z25.b, #1\n")
TEST(mova4, 4, "mova {z0.d-z3.d}, za.d[w8, 0, vgx4]\n mova {z4.d-z7.d}, za.d[w8, 1, vgx4]\n mova {z8.d-z11.d}, za.d[w8, 2, vgx4]\n mova {z12.d-z15.d}, za.d[w8, 3, vgx4]\n")
TEST(movain, 4, "mova za.d[w8, 0, vgx4], {z0.d-z3.d}\n mova za.d[w8, 1, vgx4], {z4.d-z7.d}\n mova za.d[w8, 2, vgx4], {z8.d-z11.d}\n mova za.d[w8, 3, vgx4], {z12.d-z15.d}\n")
TEST(scvtf4, 4, "scvtf {z0.s-z3.s}, {z16.s-z19.s}\n scvtf {z4.s-z7.s}, {z20.s-z23.s}\n scvtf {z8.s-z11.s}, {z24.s-z27.s}\n scvtf {z12.s-z15.s}, {z28.s-z31.s}\n")
TEST(fmla4, 4, "fmla za.s[w8, 0, vgx4], {z0.s-z3.s}, {z16.s-z19.s}\n fmla za.s[w8, 1, vgx4], {z4.s-z7.s}, {z20.s-z23.s}\n fmla za.s[w8, 2, vgx4], {z8.s-z11.s}, {z24.s-z27.s}\n fmla za.s[w8, 3, vgx4], {z12.s-z15.s}, {z28.s-z31.s}\n")
TEST(smopa, 4, "smopa za0.s, p0/m, p0/m, z0.b, z1.b\n smopa za1.s, p0/m, p0/m, z2.b, z3.b\n smopa za2.s, p0/m, p0/m, z4.b, z5.b\n smopa za3.s, p0/m, p0/m, z6.b, z7.b\n")
TEST(ldrzt, 4, "ldr zt0, [x9]\n ldr zt0, [x9]\n ldr zt0, [x9]\n ldr zt0, [x9]\n")
TEST(addza4, 4, "add za.s[w8, 0, vgx4], {z0.s-z3.s}\n add za.s[w8, 1, vgx4], {z4.s-z7.s}\n add za.s[w8, 2, vgx4], {z8.s-z11.s}\n add za.s[w8, 3, vgx4], {z12.s-z15.s}\n")
TEST(bmopa, 4, "bmopa za0.s, p0/m, p0/m, z0.s, z1.s\n bmopa za1.s, p0/m, p0/m, z2.s, z3.s\n bmopa za2.s, p0/m, p0/m, z4.s, z5.s\n bmopa za3.s, p0/m, p0/m, z6.s, z7.s\n")
int main() {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    for (int i = 0; i < 16; i++) LUT[i] = uint32_t(i) * 0x01010101u;
    struct { const char* n; void (*f)(long); int each; const char* what; } all[] = {
        {"ld1b x4", ld1x4, 4, "256 bytes"}, {"ld1b x2", ld1x2, 4, "128"}, {"ldr z", ld1x1, 4, "64"}, {"ld1rw", ld1rw, 4, "4 bytes to all"},
        {"luti4 .b x2", luti4b2, 4, "128 numbers"}, {"luti4 .b x1", luti4b1, 4, "64"}, {"luti4 .h x4", luti4h4, 4, "128 pairs"}, {"luti4 .s x4", luti4s4, 4, "64 fours"}, {"luti2 .b x4", luti2b4, 4, "256"},
        {"sdot za x4 lane", sdotl4, 4, "256 products"}, {"  the same place", sdotsame, 4, "256"}, {"sdot za x4 x4", sdotm4, 4, "256"}, {"sdot za x2 lane", sdotl2, 4, "128"}, {"sdot z", sdotz, 4, "64"}, {"sdot za x4 .h", sdoth4, 4, "128"},
        {"uzp x2", uzp2, 4, ""}, {"uzp x4", uzp4, 4, ""}, {"uzp1/uzp2", uzp1, 4, ""}, {"tbl", tbl, 4, ""}, {"eor3/and/lsr/sli", logic, 4, ""},
        {"mova z<-za x4", mova4, 4, ""}, {"mova za<-z x4", movain, 4, ""}, {"scvtf x4", scvtf4, 4, ""}, {"fmla za x4", fmla4, 4, ""}, {"add za x4", addza4, 4, ""}, {"smopa", smopa, 4, "1024"}, {"bmopa", bmopa, 4, "8192 bits"}, {"ldr zt0", ldrzt, 4, ""}};
    for (auto& a : all) {
        a.f(200000);
        double best = 1e9;
        for (int i = 0; i < 3; i++) { const double t = now(); a.f(2000000); best = std::min(best, now() - t); }
        printf("%-18s %.2f per ns  %s\n", a.n, 2e6 * a.each / best * 1e-9, a.what);
    }
}
