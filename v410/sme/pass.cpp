// What does it cost if the matrix unit reads what the processor has just written? And how else could words get there?
#include <arm_sme.h>
#include <arm_neon.h>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <pthread.h>
#include <thread>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
alignas(16384) static uint8_t BUF[1 << 22], SRC[1 << 16];
__attribute__((noinline)) static void put(uint8_t* p, size_t n, int way, uint8_t v) {
    uint8x16_t a = vdupq_n_u8(v);
    if (way == 1) { for (size_t i = 0; i < n; i += 64) __asm__ volatile("stnp %q1, %q1, [%0]\n stnp %q1, %q1, [%0, #32]" :: "r"(p + i), "w"(a) : "memory"); return; }
    for (size_t i = 0; i < n; i += 64) __asm__ volatile("stp %q1, %q1, [%0]\n stp %q1, %q1, [%0, #32]" :: "r"(p + i), "w"(a) : "memory");
    if (way == 2) for (size_t i = 0; i < n; i += 64) __asm__ volatile("dc cvac, %0" :: "r"(p + i) : "memory");
    if (way == 3) for (size_t i = 0; i < n; i += 64) __asm__ volatile("dc cvau, %0" :: "r"(p + i) : "memory");
}
__arm_locally_streaming __attribute__((noinline)) static uint64_t get(const uint8_t* p, size_t n, int ahead) {
    const svcount_t c = svptrue_c8();
    svuint8_t s = svdup_u8(0);
    for (size_t i = 0; i < n; i += 256) {
        if (ahead) for (int j = 0; j < 256; j += 64) __asm__ volatile("prfm pldl2keep, [%0]" :: "r"(p + i + ahead + j));
        const svuint8x4_t v = svld1_u8_x4(c, p + i);
        s = sveor3(s, svget4(v, 0), svget4(v, 1)); s = sveor3(s, svget4(v, 2), svget4(v, 3));
    }
    return svaddv(svptrue_b8(), s);
}
#define REP4(x) x x x x
#define TEST(NAME, BODY) \
__arm_locally_streaming __attribute__((noinline)) static void NAME(long n) { \
    const uint8_t* p = SRC; \
    __asm__ volatile("ptrue p0.b\n mov x9, %1\n mov x10, #5\n 1:\n" BODY "subs %0, %0, #1\n b.ne 1b\n" : "+r"(n), "+r"(p) :: "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "p0", "cc", "memory", \
        "z0","z1","z2","z3","z4","z5","z6","z7","z8","z9","z10","z11","z12","z13","z14","z15","z16","z17","z18","z19","z20","z21","z22","z23","z24","z25","z26","z27","z28","z29","z30","z31"); }
TEST(insr1, REP4("insr z0.d, x10\n")) // a chain
TEST(insr8, "insr z0.d, x10\n insr z1.d, x10\n insr z2.d, x10\n insr z3.d, x10\n insr z4.d, x10\n insr z5.d, x10\n insr z6.d, x10\n insr z7.d, x10\n")
TEST(fmovd, "fmov d0, x10\n fmov d1, x10\n fmov d2, x10\n fmov d3, x10\n fmov d4, x10\n fmov d5, x10\n fmov d6, x10\n fmov d7, x10\n")
TEST(dupx, "mov z0.d, x10\n mov z1.d, x10\n mov z2.d, x10\n mov z3.d, x10\n mov z4.d, x10\n mov z5.d, x10\n mov z6.d, x10\n mov z7.d, x10\n")
TEST(ldrd, "ldr d0, [x9]\n ldr d1, [x9, #8]\n ldr d2, [x9, #128]\n ldr d3, [x9, #200]\n ldr d4, [x9, #256]\n ldr d5, [x9, #512]\n ldr d6, [x9, #640]\n ldr d7, [x9, #800]\n")
TEST(ld1rd, "ld1rd {z0.d}, p0/z, [x9]\n ld1rd {z1.d}, p0/z, [x9, #8]\n ld1rd {z2.d}, p0/z, [x9, #128]\n ld1rd {z3.d}, p0/z, [x9, #200]\n ld1rd {z4.d}, p0/z, [x9, #256]\n ld1rd {z5.d}, p0/z, [x9, #400]\n ld1rd {z6.d}, p0/z, [x9, #48]\n ld1rd {z7.d}, p0/z, [x9, #80]\n")
TEST(insrld, "ldr x11, [x9]\n ldr x12, [x9, #64]\n ldr x13, [x9, #128]\n ldr x14, [x9, #256]\n insr z0.d, x11\n insr z1.d, x12\n insr z2.d, x13\n insr z3.d, x14\n ldr x11, [x9, #8]\n ldr x12, [x9, #72]\n ldr x13, [x9, #136]\n ldr x14, [x9, #264]\n insr z4.d, x11\n insr z5.d, x12\n insr z6.d, x13\n insr z7.d, x14\n")
TEST(tbl2, "tbl z0.d, {z20.d, z21.d}, z16.d\n tbl z1.d, {z21.d, z22.d}, z17.d\n tbl z2.d, {z22.d, z23.d}, z18.d\n tbl z3.d, {z23.d, z24.d}, z19.d\n tbl z4.d, {z20.d, z21.d}, z16.d\n tbl z5.d, {z21.d, z22.d}, z17.d\n tbl z6.d, {z22.d, z23.d}, z18.d\n tbl z7.d, {z23.d, z24.d}, z19.d\n")
TEST(tbl1, "tbl z0.d, {z20.d}, z16.d\n tbl z1.d, {z21.d}, z17.d\n tbl z2.d, {z22.d}, z18.d\n tbl z3.d, {z23.d}, z19.d\n tbl z4.d, {z20.d}, z16.d\n tbl z5.d, {z21.d}, z17.d\n tbl z6.d, {z22.d}, z18.d\n tbl z7.d, {z23.d}, z19.d\n")
TEST(bsl, "bsl z0.d, z0.d, z20.d, z21.d\n bsl z1.d, z1.d, z20.d, z22.d\n bsl z2.d, z2.d, z20.d, z23.d\n bsl z3.d, z3.d, z20.d, z24.d\n bsl z4.d, z4.d, z20.d, z21.d\n bsl z5.d, z5.d, z20.d, z21.d\n bsl z6.d, z6.d, z20.d, z21.d\n bsl z7.d, z7.d, z20.d, z21.d\n")
TEST(insrs, "insr z0.s, w10\n insr z1.s, w10\n insr z2.s, w10\n insr z3.s, w10\n insr z4.s, w10\n insr z5.s, w10\n insr z6.s, w10\n insr z7.s, w10\n")
TEST(ext, "ext z0.b, z0.b, z20.b, #4\n ext z1.b, z1.b, z20.b, #4\n ext z2.b, z2.b, z20.b, #4\n ext z3.b, z3.b, z20.b, #4\n ext z4.b, z4.b, z20.b, #4\n ext z5.b, z5.b, z20.b, #4\n ext z6.b, z6.b, z20.b, #4\n ext z7.b, z7.b, z20.b, #4\n")
TEST(luti2w, "mov z0.s, z20.s[1]\n mov z1.s, z20.s[2]\n mov z2.s, z20.s[3]\n mov z3.s, z21.s[1]\n mov z4.s, z21.s[1]\n mov z5.s, z22.s[2]\n mov z6.s, z22.s[3]\n mov z7.s, z23.s[1]\n")
int main() {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    struct { const char* n; void (*f)(long); int each; } all[] = {{"insr, a chain", insr1, 4}, {"insr z.d", insr8, 8}, {"insr z.s", insrs, 8}, {"fmov d, x", fmovd, 8}, {"mov z.d, x", dupx, 8}, {"ldr d", ldrd, 8}, {"ld1rd", ld1rd, 8}, {"ldr x + insr", insrld, 8}, {"tbl of 2", tbl2, 8}, {"tbl of 1", tbl1, 8}, {"bsl", bsl, 8}, {"ext", ext, 8}, {"mov z, z.s[i]", luti2w, 8}};
    for (auto& a : all) {
        a.f(200000);
        double best = 1e9;
        for (int i = 0; i < 3; i++) { const double t = now(); a.f(1000000); best = std::min(best, now() - t); }
        printf("%-16s %.2f in a ns\n", a.n, a.each * 1e6 / best / 1e9);
    }
    uint64_t sum = 0;
    for (size_t n : {size_t(4096), size_t(16384), size_t(65536), size_t(262144)}) {
        const int times = int((size_t(1) << 27) / n);
        printf("%6zu bytes, ns for 64 of them:", n);
        for (int ahead : {0, 1024}) {
            double t = now(); for (int i = 0; i < times; i++) sum += get(BUF, n, ahead); const double base = now() - t;
            printf(" | ahead %d: only read %.2f", ahead, base / times / (n / 64) * 1e9);
            for (int way = 0; way < 4; way++) {
                t = now(); for (int i = 0; i < times; i++) put(BUF, n, way, uint8_t(i)); const double w = now() - t;
                t = now(); for (int i = 0; i < times; i++) { put(BUF, n, way, uint8_t(i)); sum += get(BUF, n, ahead); } const double both = now() - t;
                printf(", %s %.2f (write %.2f)", way == 0 ? "stp" : way == 1 ? "stnp" : way == 2 ? "cvac" : "cvau", (both - w) / times / (n / 64) * 1e9, w / times / (n / 64) * 1e9);
            }
        }
        // Another core has written it.
        std::atomic<int> turn{0};
        const int few = times / 8;
        std::thread other([&] { pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0); for (int i = 0; i < few; i++) { while (turn.load() != 2 * i) __asm__("yield"); put(BUF, n, 0, uint8_t(i)); turn = 2 * i + 1; } });
        double read = 0;
        for (int i = 0; i < few; i++) { while (turn.load() != 2 * i + 1) __asm__("yield"); const double t = now(); sum += get(BUF, n, 1024); read += now() - t; turn = 2 * i + 2; }
        other.join();
        printf(" | another core %.2f\n", read / few / (n / 64) * 1e9);
    }
    printf("%llu\n", (unsigned long long)sum & 1);
}
