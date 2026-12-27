// main MODEL MEMORY N FLAGS: random tokens through one session
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "zerodram.h"
int main(int, char** v) {
    zd_model* m = zd_open(v[1], 0, std::atoi(v[4]), std::atoll(v[2]));
    if (!m) return std::printf("%s\n", zd_error()), 1;
    const int n = std::atoi(v[3]);
    zd_session* s = zd_session_open(m, n + 8);
    std::vector<int64_t> ids(static_cast<size_t>(n));
    unsigned x = 5;
    for (auto& i : ids) x = x * 1664525u + 1013904223u, i = x % 500;
    std::vector<float> h(1 << 16);
    std::printf("%d %s\n", zd_append(s, ids.data(), n, ZD_ROW, h.data(), nullptr), zd_error());
    int64_t st[12]; zd_stats(m, st);
    std::printf("least %lld helped %lld first %f\n", (long long)st[7], (long long)zd_helped(m), double(h[0]));
}
