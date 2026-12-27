#include <arm_neon.h>
#include <chrono>
#include <cstdio>
#include <pthread/qos.h>
#include <algorithm>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
template <class F> double best(F f) { double b = 1e9; for (int i = 0; i < 40; i++) { double a = now(); f(); b = std::min(b, now() - a); } return b; }
#define R4(x) x x x x
#define REP(name, body, per) { double t = best([] { for (int i = 0; i < 4000; i++) __asm__ volatile(R4(body) ::: "v0","v1","v2","v3","v4","v5","v6","v7","v8","v9","v10","v11","v12","v13","v14","v15","v16","v17","v18","v19","v20","v21","v22","v23","v24","v25","v26","v27","v28","v29","v30","v31","x9","x10"); }); printf("  %s %.2f", name, 4000 * 4 * per / (t * hz)); }
#define EIGHT(op, tail) op " v0" tail op " v1" tail op " v2" tail op " v3" tail op " v4" tail op " v5" tail op " v6" tail op " v7" tail op " v8" tail op " v9" tail op " v10" tail op " v11" tail op " v12" tail op " v13" tail op " v14" tail op " v15" tail
int main() {
    for (int slow = 1; slow >= 0; slow--) {
        pthread_set_qos_class_self_np(slow ? QOS_CLASS_BACKGROUND : QOS_CLASS_USER_INTERACTIVE, 0); double w = now(); while (now() - w < .3) {}
        for (int k = 0; k < 2; k++) {
        double c = best([] { for (int i = 0; i < 4000; i++) __asm__ volatile(R4("add x9,x9,#1\nadd x9,x9,#1\nadd x9,x9,#1\nadd x9,x9,#1\n") ::: "x9"); }); double hz = 64000 / c; printf("%s %.2f GHz, per cycle:", slow ? "slow core" : "fast core", hz / 1e9);
        REP("sdot", EIGHT("sdot", ".4s,v20.16b,v21.16b\n"), 16) REP("sdot by element", EIGHT("sdot", ".4s,v20.16b,v21.4b[0]\n"), 16)
        REP("smmla", ".arch_extension i8mm\n" EIGHT("smmla", ".4s,v20.16b,v21.16b\n"), 16) REP("usdot", ".arch_extension i8mm\n" EIGHT("usdot", ".4s,v20.16b,v21.16b\n"), 16)
        REP("zip1", EIGHT("zip1", ".4s,v20.4s,v21.4s\n"), 16) REP("eor3", EIGHT("eor3", ".16b,v20.16b,v21.16b,v22.16b\n"), 16) REP("bif", EIGHT("bif", ".16b,v20.16b,v21.16b\n"), 16) REP("sli", EIGHT("sli", ".16b,v20.16b,#1\n"), 16)
        REP("ushr", EIGHT("ushr", ".16b,v20.16b,#3\n"), 16) REP("and", EIGHT("and", ".16b,v20.16b,v21.16b\n"), 16) REP("ext", EIGHT("ext", ".16b,v20.16b,v21.16b,#4\n"), 16) REP("tbl", EIGHT("tbl", ".16b,{v20.16b},v21.16b\n"), 16) REP("smlal", EIGHT("smlal", ".8h,v20.8b,v21.8b\n"), 16) REP("mul16", EIGHT("mla", ".8h,v20.8h,v21.8h\n"), 16) REP("add", EIGHT("add", ".4s,v20.4s,v21.4s\n"), 16) REP("sadalp", EIGHT("sadalp", ".4s,v20.8h\n"), 16)
        printf("\n"); }
    }
}
