// loop MODEL THREADS MEMORY_MB TEXT.i32 ROWS SECONDS: passes with so many rows of a real text, for a sampler
#include "zerodram.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <vector>
#include <unistd.h>
#include <libproc.h>
#include <sys/resource.h>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static double joules() { rusage_info_v6 r{}; proc_pid_rusage(getpid(), RUSAGE_INFO_V6, reinterpret_cast<rusage_info_t*>(&r)); return double(r.ri_energy_nj) / 1e9; }
int main(int c, char** v) {
    zd_model* m = zd_open(v[1], atoi(v[2]), 64, int64_t(atof(v[3]) * 1e6)); if (!m) return printf("%s\n", zd_error()), 1;
    std::ifstream f(v[4], std::ios::binary | std::ios::ate); std::vector<int32_t> t(size_t(f.tellg()) / 4); f.seekg(0); f.read((char*)t.data(), long(t.size() * 4));
    std::vector<int64_t> ids(t.begin(), t.end()); const int k = atoi(v[5]); int64_t o[13]; zd_info(m, o); std::vector<float> h(size_t(o[1]) * 16);
    zd_power(ZD_FULL); sleep(1);
    zd_session* s = zd_session_open(m, 4000); int at = 300; uint32_t id; float score;
    if (zd_append(s, ids.data(), at, 0, h.data(), nullptr)) return printf("%s\n", zd_error()), 1;
    // twice through the same part: the second time its experts are in memory
    const int part = 240; double T = 0, J = 0; int n = 0;
    for (int round = 0; ; round++) {
        zd_truncate(s, 300); at = 300; if (round == 1) { printf("go %d\n", getpid()); fflush(stdout); }
        const double t0 = now(), j0 = joules(); int passes = 0;
        for (; at + k <= 300 + part; at += k, passes++) if (zd_append(s, &ids[size_t(at)], k, 0, h.data(), nullptr) || zd_select(m, h.data(), k > 0 ? 1 : 1, 1, 1, &id, &score)) return printf("%s\n", zd_error()), 1;
        if (round) { T += now() - t0; J += joules() - j0; n += passes; }
        if (T > atof(v[6])) break;
    }
    printf("%d rows, %d passes: %.1f ms and %.3f J per pass, %.1f W\n", k, n, T / n * 1e3, J / n, J / T);
}
