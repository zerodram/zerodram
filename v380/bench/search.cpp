// one thread: time of the search for 8 rows through an index of N leaves, in its parts
#include "quads.hpp"
#include "kernels.hpp"
#include "port.hpp"
#include <chrono>
#include <cstdio>
#include <random>
#include <memory>
#include <pthread.h>
using namespace zd;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int c, char** v) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    const int N = c > 1 ? atoi(v[1]) : 4096, KEYS = 32;
    std::unique_ptr<Leaf[]> leaf(new Leaf[size_t(N)]); std::mt19937 r(1);
    for (int i = 0; i < N; i++) { auto* p = reinterpret_cast<uint32_t*>(&leaf[size_t(i)].key[0][0][0]); for (int j = 0; j < 1024; j++) p[j] = r() & 0x3f3f3f3f; for (int j = 0; j < 4096; j++) if (r() & 1) (&leaf[size_t(i)].key[0][0][0])[j] = int8_t(-(&leaf[size_t(i)].key[0][0][0])[j]); for (float& s : leaf[size_t(i)].scale) s = .5f + float(r() % 1000) / 1000; }
    alignas(64) int8_t q[32 * 128]; for (int8_t& x : q) x = int8_t(int(r() % 255) - 127); float own[32]; for (float& x : own) x = .01f;
    alignas(64) uint8_t packed[32 * 128]; const Isa* isa = sme_isa(); if (!isa) return 1; isa->pack(reinterpret_cast<uint8_t*>(q), 32, 128, packed);
    alignas(64) static int32_t sum[8][8][4][32]; Top best[8]; double unit = 0, rest = 0, both = 0; std::vector<int> got[2][8];
    for (int turn = 0; turn < 7; turn++) for (int way = 0; way < 2; way++) {
        const float least = turn ? 2 : -1; (void)least;
        for (Top& b : best) b.begin(512, 640.f);
        const double t0 = now(); double u = 0;
        for (int e = N; e > 0; e -= 8) {
            const double a = now(); isa->search(packed, 128, leaf[size_t(e - 8)].key[0][0], sizeof(Leaf), 8, sum[0][0][0]); u += now() - a;
            if (way == 0) { for (int j = 0; j < 8; j++) for (int k = 8; k-- > 0;) { float s[32]; leaf[size_t(e - 8 + k)].weigh(sum[k][j], own + 4 * j, false, s); best[j].add(s, KEYS, (e - 8 + k) * KEYS); } }
            else for (int k = 8; k-- > 0;) for (int j = 0; j < 8; j++) { float s[32]; leaf[size_t(e - 8 + k)].weigh(sum[k][j], own + 4 * j, false, s); best[j].add(s, KEYS, (e - 8 + k) * KEYS); }
        }
        const double t = now() - t0; if (turn) { unit = u; rest = t - u; both = t; } for (int j = 0; j < 8; j++) best[j].take(got[way][j]);
        if (turn == 6) printf("way %d: unit %.0f ns, float and best %.0f, all %.0f ns per leaf; %zu found\n", way, 1e9 * unit / N, 1e9 * rest / N, 1e9 * both / N, got[way][0].size());
    }
    for (int j = 0; j < 8; j++) if (got[0][j] != got[1][j]) puts("different");
}
