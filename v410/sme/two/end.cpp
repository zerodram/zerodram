// What does the end of a panel cost? 64 sets of 12 bmopa, then different ends.
#include <arm_sme.h>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <pthread.h>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
#define B(t, y, w) "bmopa za" #t ".s, p0/m, p0/m, z" #y ".s, z" #w ".s\n"
#define SETS "mov x10, #64\n 2:\n" B(0, 0, 8) B(1, 0, 9) B(2, 1, 8) B(3, 1, 9) B(0, 2, 10) B(1, 2, 11) B(2, 3, 12) B(3, 3, 13) B(0, 4, 14) B(1, 4, 15) B(2, 5, 16) B(3, 5, 17) "subs x10, x10, #1\n b.ne 2b\n"
#define M4(d, e, t, n) "mova {z" #d ".s-z" #e ".s}, za" #t "h.s[w12, " #n "]\n"
#define ROWS(t) "mov w12, #0\n" M4(16, 19, t, 0:3) "mov w12, #4\n" M4(20, 23, t, 0:3) "mov w12, #8\n" M4(16, 19, t, 0:3) "mov w12, #12\n" M4(20, 23, t, 0:3)
#define A4(d, e, n) "mova {z" #d ".d-z" #e ".d}, za.d[w8, " #n ", vgx4]\n"
#define ARRAY "mov w8, #0\n" A4(16, 19, 0) A4(20, 23, 1) A4(16, 19, 2) A4(20, 23, 3) A4(16, 19, 4) A4(20, 23, 5) A4(16, 19, 6) A4(20, 23, 7) "mov w8, #8\n" A4(16, 19, 0) A4(20, 23, 1) A4(16, 19, 2) A4(20, 23, 3) A4(16, 19, 4) A4(20, 23, 5) A4(16, 19, 6) A4(20, 23, 7)
#define SD(a, z, l) "sdot z" #a ".s, z" #z ".h, z7.h[" #l "]\n"
#define WORK4 SD(24, 16, 0) SD(25, 17, 1) SD(26, 18, 2) SD(27, 19, 3) SD(24, 20, 0) SD(25, 21, 1) SD(26, 22, 2) SD(27, 23, 3)
#define LOOP(NAME, BODY) \
__arm_locally_streaming __arm_new("za") __attribute__((noinline)) static void NAME(const uint8_t* p, long n) { svzero_za(); \
    __asm__ volatile("ptrue pn8.b\n ptrue p0.b\n mov x9, %1\n 1:\n" BODY "subs %0, %0, #1\n b.ne 1b\n" : "+r"(n), "+r"(p) :: "x8", "x9", "x10", "x12", "p0", "p8", "cc", "memory", \
        "z0","z1","z2","z3","z4","z5","z6","z7","z8","z9","z10","z11","z12","z13","z14","z15","z16","z17","z18","z19","z20","z21","z22","z23","z24","z25","z26","z27","z28","z29","z30","z31"); }
LOOP(none, SETS)
LOOP(zero, SETS "zero {za}\n")
LOOP(one, SETS "mov w12, #0\n" M4(16, 19, 0, 0:3))
LOOP(rows, SETS ROWS(0) ROWS(1) ROWS(2) ROWS(3))
LOOP(zerorows, SETS ROWS(0) ROWS(1) ROWS(2) ROWS(3) "zero {za}\n")
LOOP(array, SETS ARRAY)
LOOP(arrayzero, SETS ARRAY "zero {za}\n")
LOOP(arraywork, SETS "mov w8, #0\n" A4(16, 19, 0) A4(20, 23, 1) WORK4 A4(16, 19, 2) A4(20, 23, 3) WORK4 A4(16, 19, 4) A4(20, 23, 5) WORK4 A4(16, 19, 6) A4(20, 23, 7) WORK4 "mov w8, #8\n" A4(16, 19, 0) A4(20, 23, 1) WORK4 A4(16, 19, 2) A4(20, 23, 3) WORK4 A4(16, 19, 4) A4(20, 23, 5) WORK4 A4(16, 19, 6) A4(20, 23, 7) WORK4 "zero {za}\n")
LOOP(onlyrows, ROWS(0) ROWS(1) ROWS(2) ROWS(3))
LOOP(onlyarray, ARRAY)
int main() {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    uint8_t* p = static_cast<uint8_t*>(aligned_alloc(16384, 1 << 20));
    struct { const char* n; void (*f)(const uint8_t*, long); } all[] = {{"64 sets", none}, {"+ zero", zero}, {"+ 1 move", one}, {"+ 16 moves of rows", rows}, {"  and zero", zerorows}, {"+ 16 moves, array", array}, {"  and zero", arrayzero}, {"  with sums", arraywork}, {"only the rows", onlyrows}, {"only the array", onlyarray}};
    none(p, 1000000);
    for (auto& a : all) { double best = 1e9; for (int i = 0; i < 3; i++) { const double t = now(); a.f(p, 100000); best = std::min(best, now() - t); } printf("%-20s %.1f ns\n", a.n, best / 1e5 * 1e9); }
}
