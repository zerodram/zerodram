// ahead MODEL MEMORY_MB ROWS SECONDS FAR,FAR,...: passes with ROWS new tokens, blocks of 6 passes with each distance in turn
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>
#define private public
#include "power.hpp"
#include "experts.hpp"
#undef private
#include "heat.hpp"
#include "model.hpp"
#include "pool.hpp"
#include "zerodram.h"
#include <chrono>
#include <pthread/qos.h>
#include <unistd.h>
extern int zd_far; namespace zd { int zd_twice = 0; uint64_t zd_time[64][8]; }
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int, char** v) {
    zd_model* m = zd_open(v[1], 0, 64, int64_t(atof(v[2]) * 1e6)); if (!m) return printf("%s\n", zd_error()), 1;
    std::ifstream f(std::string(getenv("S")) + "/t/mtpq/p-foto.i32", std::ios::binary | std::ios::ate); std::vector<int32_t> t(size_t(f.tellg()) / 4); f.seekg(0); f.read((char*)t.data(), long(t.size() * 4));
    std::ifstream f2(std::string(getenv("S")) + "/t/mtpq/t-foto.i32", std::ios::binary | std::ios::ate); std::vector<int32_t> t2(size_t(f2.tellg()) / 4); f2.seekg(0); f2.read((char*)t2.data(), long(t2.size() * 4));
    std::vector<int64_t> ids(t.begin(), t.end()); const int begin = int(ids.size()); ids.insert(ids.end(), t2.begin(), t2.end());
    const int rows = atoi(v[3]); const double seconds = atof(v[4]); std::vector<int> far; for (char* s = strtok(v[5], ","); s; s = strtok(nullptr, ",")) far.push_back(atoi(s));
    int64_t o[13]; zd_info(m, o); std::vector<float> h(size_t(o[1]) * 16);
    static const qos_class_t K[] = {QOS_CLASS_BACKGROUND, QOS_CLASS_UTILITY, QOS_CLASS_DEFAULT, QOS_CLASS_USER_INITIATED, QOS_CLASS_USER_INTERACTIVE};
    if (getenv("STEP")) zd::Power::step.store(atoi(getenv("STEP"))), pthread_set_qos_class_self_np(K[atoi(getenv("CALLER"))], 0); else zd_power(ZD_FULL);
    zd_session* s = zd_session_open(m, 4000); int at = begin; const int most = int(ids.size()) - 16;
    if (zd_append(s, ids.data(), at, 0, h.data(), nullptr)) return printf("%s\n", zd_error()), 1;
    const auto pass = [&] { if (at + rows > most) { zd_truncate(s, begin); at = begin; } std::vector<zd_lane> lane; for (int r = 0; r < rows; r++) lane.push_back({s, ids[size_t(at + r)], h.data() + r * o[1]}); if (zd_run(lane.data(), rows)) printf("%s\n", zd_error()), exit(1); at += rows; };
    const double t0 = now(); while (now() - t0 < 25 && (now() - t0 < 6 || m->store->away || m->store->filled < m->store->usual.size())) pass();
    { std::memset(zd::zd_time, 0, sizeof zd::zd_time); const double a = now(); int n = 0; while (now() - a < seconds) pass(), n++; const double all = (now() - a) * 1e3 / n; static const char* const N[] = {"start", "dot", "floats", "gate", "encode", "wait", "copy", "ALL"}; double sum[8] = {}; for (int i = 0; i < 8; i++) for (int k = 0; k < 8; k++) sum[k] += double(zd::zd_time[i][k]) / n / 1e6 / 8;
      printf("%.2f ms a pass, %.2f in the experts; ms per thread:", all, double(zd::zd_time[60][0]) / n / 1e6); for (int k = 0; k < 8; k++) printf(" %s %.2f", N[k], sum[k]); puts(""); printf("%.0f degrees\n", zd::hottest()); return 0; }
    std::vector<std::vector<double>> ms(far.size()); std::vector<double> joule(far.size()); std::vector<int> count(far.size()); const double start = now(); int64_t q0[12], q1[12]; zd_stats(m, q0); int all = 0;
    for (int b = 0; now() - start < seconds; b++) { const size_t k = size_t(b) % far.size(); zd_far = far[(k + size_t(b) / far.size()) % far.size()]; const size_t w = (k + size_t(b) / far.size()) % far.size(); pass(); const double j = zd::Power::joules(); for (int i = 0; i < 6; i++) { const double a = now(); pass(); ms[w].push_back((now() - a) * 1e3); all++; } joule[w] += zd::Power::joules() - j; count[w] += 6; }
    zd_stats(m, q1); for (size_t w = 0; w < far.size(); w++) { std::sort(ms[w].begin(), ms[w].end()); double s2 = 0; const size_t n = ms[w].size(); for (size_t i = n / 10; i < n - n / 10; i++) s2 += ms[w][i]; printf("far %5d: median %.2f ms, middle mean %.2f, best tenth %.2f, %.4f J, %zu passes\n", far[w], ms[w][n / 2], s2 / double(n - 2 * (n / 10)), ms[w][n / 10], joule[w] / count[w], n); }
    printf("%.1f experts read per pass, %.0f degrees\n", double(q1[9] - q0[9]) / all, zd::hottest());
}
