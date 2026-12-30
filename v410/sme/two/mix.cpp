// The instructions of a set with 6 planes, by hand, over so many bytes.
#include <arm_sme.h>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <pthread.h>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
#define B(t, y, w) "bmopa za" #t ".s, p0/m, p0/m, z" #y ".s, z" #w ".s\n"
#define L(r, s, o) "ld1w {z" #r ".s-z" #s ".s}, pn8/z, [x9, #" #o ", mul vl]\n"

#define T(d, s, i) "tbl z" #d ".s, {z" #s ".s}, z" #i ".s\n"
#define E3(d, a, b) "eor3 z" #d ".d, z" #d ".d, z" #a ".d, z" #b ".d\n"
#define LOOP(NAME, BODY, STEP) \
__arm_locally_streaming __arm_new("za") __attribute__((noinline)) static void NAME(const uint8_t* p, long n) { svzero_za(); \
    __asm__ volatile("ptrue pn8.b\n ptrue p0.b\n mov x9, %1\n 1:\n" BODY "add x9, x9, #" #STEP "\n subs %0, %0, #1\n b.ne 1b\n" : "+r"(n), "+r"(p) :: "x9", "p0", "p8", "cc", "memory", \
        "z0","z1","z2","z3","z4","z5","z6","z7","z8","z9","z10","z11","z12","z13","z14","z15","z16","z17","z18","z19","z20","z21","z22","z23","z24","z25","z26","z27","z28","z29","z30","z31"); }
// 24..31: constants. y = z0..z5 from z31. data z8..z17
#define PARITY T(18, 9, 24) T(19, 8, 25) T(20, 9, 25) T(21, 8, 26) E3(18, 19, 20) E3(21, 8, 20)
#define SHIFTS T(1, 31, 27) T(2, 31, 28) T(3, 31, 29) T(4, 31, 30) T(5, 31, 26)
LOOP(plain, L(8, 9, 0) PARITY SHIFTS B(0, 31, 8) B(1, 31, 9) B(2, 1, 18) B(3, 1, 21) L(10, 11, 2) B(0, 2, 10) B(1, 2, 11) L(12, 13, 4) B(2, 3, 12) B(3, 3, 13) L(14, 15, 6) B(0, 4, 14) B(1, 4, 15) L(16, 17, 8) B(2, 5, 16) B(3, 5, 17), 640)
LOOP(noalu, L(8, 9, 0) B(0, 31, 8) B(1, 31, 9) B(2, 1, 18) B(3, 1, 21) L(10, 11, 2) B(0, 2, 10) B(1, 2, 11) L(12, 13, 4) B(2, 3, 12) B(3, 3, 13) L(14, 15, 6) B(0, 4, 14) B(1, 4, 15) L(16, 17, 8) B(2, 5, 16) B(3, 5, 17), 640)
LOOP(nobm, L(8, 9, 0) PARITY SHIFTS L(10, 11, 2) L(12, 13, 4) L(14, 15, 6) L(16, 17, 8), 640)
LOOP(only, L(8, 9, 0) L(10, 11, 2) L(12, 13, 4) L(14, 15, 6) L(16, 17, 8), 640)
// The loads of the next set before the work on this one, and four registers at once.

int main() {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    uint8_t* p = static_cast<uint8_t*>(aligned_alloc(16384, 16 << 20));
    for (size_t i = 0; i < 16 << 20; i++) p[i] = uint8_t(i * 7);
    struct { const char* n; void (*f)(const uint8_t*, long); } all[] = {{"plain", plain}, {"without tbl, eor3", noalu}, {"without bmopa", nobm}, {"only loads", only}};
    for (int j = 0; j < 2000; j++) plain(p, 1000);
    for (auto& a : all) {
        printf("%-20s", a.n);
        for (long sets : {4L, 64L, 1000L, 8000L}) {
            const long times = 4000000 / sets;
            double best = 1e9;
            for (int i = 0; i < 3; i++) { const double t = now(); for (long k = 0; k < times; k++) a.f(p, sets); best = std::min(best, now() - t); }
            printf(" | %5ld KB: %.2f ns a set", sets * 640 / 1024, best / double(times) / double(sets) * 1e9);
        }
        printf("\n");
    }
}
