// two MODEL [SECONDS]: products on one core with real weights: some experts and the big matrices of three layers, for 1 to 8 rows. Prints a check sum of all results.
#include <atomic>
#include <mutex>
#include <vector>
#include <condition_variable>
#include <functional>
#include <thread>
#include <deque>
#include <memory>
#include <string>
#define private public
#include "experts.hpp"
#undef private
#include "grid.hpp"
#include "model.hpp"
#include "zerodram.h"
#include <chrono>
#include <cstdio>
#include <pthread/qos.h>
#include <random>
using namespace zd;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
#include <libproc.h>
#include <sys/resource.h>
#include <unistd.h>
static uint64_t cycles() { rusage_info_v6 r{}; proc_pid_rusage(getpid(), RUSAGE_INFO_V6, reinterpret_cast<rusage_info_t*>(&r)); return r.ri_cycles; }
int main(int c, char** v) {
    zd_model* m = zd_open(v[1], 1, 0, int64_t(4e9)); if (!m) return printf("%s\n", zd_error()), 1;
    const int dim = int(m->h.dim), hidden = int(m->h.hidden); Store* s = m->store.get(); std::mt19937 rng(7); const double seconds = c > 2 ? atof(v[2]) : .25;
    struct Set { std::string name; std::vector<std::vector<uint8_t>> data; std::vector<Tree> tree; double weights = 0; }; std::vector<Set> all(4); all[0].name = "experts, cached"; all[1].name = "experts"; all[2].name = "matrices, cached"; all[3].name = "matrices";
    const auto keep = [&](Set& o, const uint8_t* p, size_t n) { o.data.emplace_back(n + 64); uint8_t* q = o.data.back().data(); q += (16 - reinterpret_cast<uintptr_t>(q) % 16) % 16; std::memcpy(q, p, n); return q; };
    for (auto& d : all) d.data.reserve(100), d.tree.reserve(200);
    for (int i = 0; i < 26; i++) { int e = int(rng() % 40) * 256 + int(rng() % 256); s->clear(0); s->plan(&e, nullptr, 1); const uint8_t* p = s->take(e); if (s->files[e].bytes > 100000) for (int w = i < 1 ? 0 : 1; w < 2; w++) { const uint8_t* q = keep(all[size_t(w)], p, size_t(s->files[e].bytes)); const Expert x(q, dim, hidden, false); for (int t = 0; t < 2; t++) all[size_t(w)].tree.push_back(x.t[t]), all[size_t(w)].weights += 32. * x.t[t].panels * x.t[t].k; } s->drop(e); s->rest(); }
    for (int l = 5; l < 8; l++) for (int i : {3, 4}) { Tree t = m->hybrid[size_t(l)].m[i].t; if (l == 5 && i == 3) { Tree u = t; u.panels = 24; all[2].tree.push_back(u); all[2].weights += 32. * u.panels * u.k; } all[3].tree.push_back(t); all[3].weights += 32. * t.panels * t.k; }
    pthread_set_qos_class_self_np(getenv("SLOW") ? QOS_CLASS_BACKGROUND : QOS_CLASS_USER_INTERACTIVE, 0); constexpr int N = 8;
    if (getenv("SLOW")) { const double w = now(); while (now() - w < 1.5) {} }
    std::vector<std::vector<int8_t>> x(N, std::vector<int8_t>(8192 + 64)), rest(N, std::vector<int8_t>(8192 + 64)); std::vector<std::vector<int32_t>> sum(N, std::vector<int32_t>(2048)); std::vector<Row> row;
    for (int r = 0; r < N; r++) { for (int i = 0; i < 8192; i++) x[size_t(r)][size_t(i)] = int8_t(int(rng() % 255) - 127); for (int i = 0; i < 60; i++) { const size_t at = rng() % 8192; x[size_t(r)][at] = 127; rest[size_t(r)][at] = int8_t(rng() % 100); } for (size_t g = 0; g < 2048; g++) for (int i = 0; i < 4; i++) sum[size_t(r)][g] += x[size_t(r)][4 * g + size_t(i)] + rest[size_t(r)][4 * g + size_t(i)]; row.push_back({x[size_t(r)].data(), rest[size_t(r)].data(), sum[size_t(r)].data()}); }
    uint64_t check = 0; for (auto& d : all) { printf("%-17s %6.1f M:", d.name.c_str(), d.weights / 1e6); double first = 0;
        for (int rows : {1, 2, 4}) { alignas(64) int32_t acc[32 * N]; double best = 1e9, least = 1e18; const double t0 = now(); for (int k = 0; now() - t0 < seconds || k < 3; k++) { const double a = now(); const uint64_t c0 = cycles(); for (const Tree& t : d.tree) for (int p = 0; p < t.panels; p++) { grid_dot(t, p, rows, row.data(), acc); if (!k) for (int i = 0; i < 32 * rows; i++) check = check * 0x9e3779b97f4a7c15u + uint32_t(acc[i]); } best = std::min(best, now() - a); least = std::min(least, double(cycles() - c0)); }
            if (rows == 1) first = least; printf("  %d: %5.1f G/s %5.2f (%.2f)", rows, d.weights / best / 1e9, least / d.weights * 128, least / first); }
        printf("\n"); }
    printf("check %016llx\n", (unsigned long long)check);
}
