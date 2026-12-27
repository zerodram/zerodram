#include "../../big/neural/src/neural.hpp"
#include <arm_neon.h>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <dlfcn.h>
#include <vector>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int, char** v) {
    void* l = dlopen(v[1], RTLD_NOW);
    if (!l) { puts(dlerror()); return 1; }
    double t = now();
    zd::Neural* n = reinterpret_cast<zd::Neural* (*)()>(dlsym(l, "zd_neural"))();
    printf("engine %p %.3f s\n", (void*)n, now() - t);
    const auto fill = [](const zd::Neural::Sheet& s, float by) {
        unsigned z = 1;
        for (int r = 0; r < s.rows; r++) for (int c = 0; c < s.columns; c++) z = z * 1664525u + 1013904223u, ((float16_t*)s.p)[r * s.stride + c] = float16_t((int(z >> 16) % 2001 - 1000) / 1000.f * by);
    };
    for (auto [R, K, N] : {std::array<int, 3>{1024, 2048, 4128}, {1024, 2048, 2048}, {1024, 256, 8192}, {1024, 2048, 288}, {512, 2048, 4128}, {256, 2048, 4128}}) {
        zd::Neural::Sheet x, w, y;
        n->sheet(R, K, x), n->sheet(K, N, w), n->sheet(R, N, y);
        fill(x, 1), fill(w, .1f);
        t = now();
        const char* e = n->product(x, w, y);
        printf("%d %d %d first %.3f s %s ", R, K, N, now() - t, e ? e : "good");
        t = now();
        int c = 0;
        while (now() - t < .5) n->product(x, w, y), c++;
        t = (now() - t) / c;
        double err = 0, all = 0;
        for (int r = 0; r < R; r += 97) for (int j = 0; j < N; j += 111) {
            double s = 0;
            for (int k = 0; k < K; k++) s += double(((float16_t*)x.p)[r * x.stride + k]) * double(((float16_t*)w.p)[k * w.stride + j]);
            const double d = double(((float16_t*)y.p)[r * y.stride + j]) - s;
            err += d * d, all += s * s;
        }
        printf("then %.3f ms, %.2f TMAC/s, error %.6f, stride %zu\n", t * 1e3, double(R) * K * N / t / 1e12, std::sqrt(err / all), y.stride);
    }
    for (int R : {64, 256, 1024}) {
        zd::Neural::Sheet x, w, b, u, c, y;
        n->sheet(R, 2048, x), n->sheet(2048, 1024, w), n->sheet(1, 1024, b), n->sheet(512, 2048, u), n->sheet(1, 2048, c), n->sheet(R, 2048, y);
        fill(x, 1), fill(w, .1f), fill(b, .1f), fill(u, .1f), fill(c, .1f);
        t = now();
        const char* e = n->expert(x, w, b, u, c, y);
        printf("expert %d first %.3f s %s ", R, now() - t, e ? e : "good");
        t = now();
        int k = 0;
        while (now() - t < .5) n->expert(x, w, b, u, c, y), k++;
        t = (now() - t) / k;
        double err = 0, all = 0;
        const auto at = [](const zd::Neural::Sheet& s, int r, int q) { return double(((float16_t*)s.p)[r * s.stride + q]); };
        for (int r = 0; r < R; r += 31) {
            std::vector<double> h(512);
            for (int j = 0; j < 512; j++) {
                double g = at(b, 0, j), a = at(b, 0, 512 + j);
                for (int i = 0; i < 2048; i++) g += at(x, r, i) * at(w, i, j), a += at(x, r, i) * at(w, i, 512 + j);
                h[j] = g / (1 + std::exp(-g)) * a;
            }
            for (int j = 0; j < 2048; j += 111) {
                double s = at(c, 0, j);
                for (int i = 0; i < 512; i++) s += h[i] * at(u, i, j);
                const double d = at(y, r, j) - s;
                err += d * d, all += s * s;
            }
        }
        printf("then %.3f ms, error %.6f\n", t * 1e3, std::sqrt(err / all));
    }
}
