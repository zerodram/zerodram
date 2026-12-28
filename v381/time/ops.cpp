// How many vector instructions of one kind a core starts per cycle: 24 independent ones in a loop. A chain of additions gives the clock
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <pthread.h>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
#define R8(op, a) op(a##0) op(a##1) op(a##2) op(a##3)
static double hertz() { double best = 1e9; for (int t = 0; t < 3; t++) { long n = 10000, x = 0; const double s = now(); __asm__ volatile("1:\n add %1, %1, #1\n add %1, %1, #1\n add %1, %1, #1\n add %1, %1, #1\n add %1, %1, #1\n add %1, %1, #1\n add %1, %1, #1\n add %1, %1, #1\n subs %0, %0, #1\n b.ne 1b\n" : "+r"(n), "+r"(x) : : "cc"); const double d = now() - s; if (d < best) best = d; } return 80000 / best; }
#define TEST(name, text) { double most = 0; for (int t = 0; t < 30; t++) { long n = 10000; const double c = hertz(), s = now(); __asm__ volatile("1:\n" text "subs %0, %0, #1\n b.ne 1b\n" : "+r"(n) : : "cc", "v0","v1","v2","v3","v4","v5","v6","v7","v8","v9","v10","v11","v12","v13","v14","v15","v16","v17","v18","v19","v20","v21","v22","v23","v24","v25","v26","v27","v28","v29","v30","v31"); const double d = now() - s, e = hertz(); if (c / e < 1.02 && e / c < 1.02) { const double r = 24. * 10000 / (d * (c > e ? c : e)); if (r > most) most = r; } } std::printf("%-28s %.2f per cycle\n", name, most); }
#define E1(op, tail) op " v0.16b, v30.16b" tail "\n" op " v1.16b, v30.16b" tail "\n" op " v2.16b, v30.16b" tail "\n" op " v3.16b, v30.16b" tail "\n" op " v4.16b, v30.16b" tail "\n" op " v5.16b, v30.16b" tail "\n" op " v6.16b, v30.16b" tail "\n" op " v7.16b, v30.16b" tail "\n" op " v8.16b, v30.16b" tail "\n" op " v9.16b, v30.16b" tail "\n" op " v10.16b, v30.16b" tail "\n" op " v11.16b, v30.16b" tail "\n"
#define E2(op, tail) E1(op, tail) op " v12.16b, v30.16b" tail "\n" op " v13.16b, v30.16b" tail "\n" op " v14.16b, v30.16b" tail "\n" op " v15.16b, v30.16b" tail "\n" op " v16.16b, v30.16b" tail "\n" op " v17.16b, v30.16b" tail "\n" op " v18.16b, v30.16b" tail "\n" op " v19.16b, v30.16b" tail "\n" op " v20.16b, v30.16b" tail "\n" op " v21.16b, v30.16b" tail "\n" op " v22.16b, v30.16b" tail "\n" op " v23.16b, v30.16b" tail "\n"
#define D1(i, tail) "sdot v" #i ".4s, v30.16b, v31" tail "\n"
#define D2(tail) D1(0,tail) D1(1,tail) D1(2,tail) D1(3,tail) D1(4,tail) D1(5,tail) D1(6,tail) D1(7,tail) D1(8,tail) D1(9,tail) D1(10,tail) D1(11,tail) D1(12,tail) D1(13,tail) D1(14,tail) D1(15,tail) D1(16,tail) D1(17,tail) D1(18,tail) D1(19,tail) D1(20,tail) D1(21,tail) D1(22,tail) D1(23,tail)
#define E3(op, tail) op " v0.4s, v30.4s" tail "\n" op " v1.4s, v30.4s" tail "\n" op " v2.4s, v30.4s" tail "\n" op " v3.4s, v30.4s" tail "\n" op " v4.4s, v30.4s" tail "\n" op " v5.4s, v30.4s" tail "\n" op " v6.4s, v30.4s" tail "\n" op " v7.4s, v30.4s" tail "\n" op " v8.4s, v30.4s" tail "\n" op " v9.4s, v30.4s" tail "\n" op " v10.4s, v30.4s" tail "\n" op " v11.4s, v30.4s" tail "\n" op " v12.4s, v30.4s" tail "\n" op " v13.4s, v30.4s" tail "\n" op " v14.4s, v30.4s" tail "\n" op " v15.4s, v30.4s" tail "\n" op " v16.4s, v30.4s" tail "\n" op " v17.4s, v30.4s" tail "\n" op " v18.4s, v30.4s" tail "\n" op " v19.4s, v30.4s" tail "\n" op " v20.4s, v30.4s" tail "\n" op " v21.4s, v30.4s" tail "\n" op " v22.4s, v30.4s" tail "\n" op " v23.4s, v30.4s" tail "\n"
int main() {
    for (int slow = 0; slow < 2; slow++) {
        pthread_set_qos_class_self_np(slow ? QOS_CLASS_BACKGROUND : QOS_CLASS_USER_INTERACTIVE, 0);
        for (const double q = now(); now() - q < .3;) hertz(); const double clock = hertz();
        std::printf("%s core, %.2f GHz\n", slow ? "small" : "fast", clock / 1e9);
        TEST("and", E2("and", ", v31.16b")) TEST("ushr", E2("ushr", ", #2")) TEST("shl", E2("shl", ", #2")) TEST("sli", E2("sli", ", #2")) TEST("sri", E2("sri", ", #2")) TEST("ext", E2("ext", ", v30.16b, #4")) TEST("eor3", E2("eor3", ", v31.16b, v29.16b")) TEST("bsl", E2("bsl", ", v31.16b")) TEST("bif", E2("bif", ", v31.16b")) TEST("add", E2("add", ", v31.16b")) TEST("bic", E2("bic", ", v31.16b")) TEST("eor", E2("eor", ", v31.16b")) TEST("orr", E2("orr", ", v31.16b")) TEST("ushr 32 bits", E3("ushr", ", #2")) TEST("shl 32 bits", E3("shl", ", #2")) TEST("sdot vector", D2(".16b")) TEST("sdot element", D2(".4b[0]"))
    }
}
