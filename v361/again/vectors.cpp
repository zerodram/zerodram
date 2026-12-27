// vectors MODEL OUT: the vector of every token at the input, 16 bit floats
#define private public
#define protected public
#include "hybrid.hpp"
#undef private
#undef protected
#include <cstdio>
#include <vector>
#include <thread>
int main(int c, char** v) {
    zd_model* m = zd_open(v[1], 1, 1, int64_t(3) << 30); if (!m) return printf("%s\n", zd_error()), 1;
    const int D = int(m->h.dim); const int64_t N = m->h.vocab; std::vector<float16_t> all(size_t(N) * size_t(D)); std::vector<std::thread> t;
    for (int k = 0; k < 6; k++) t.emplace_back([&, k] { std::vector<float> y(static_cast<size_t>(D)); for (int64_t i = k; i < N; i += 6) { zd::Decoder::token(*m, i, y.data()); for (int d = 0; d < D; d++) all[size_t(i) * size_t(D) + size_t(d)] = float16_t(y[size_t(d)]); } });
    for (auto& x : t) x.join();
    FILE* f = fopen(v[2], "wb"); fwrite(all.data(), 2, all.size(), f); fclose(f); printf("%lld words\n", (long long)N);
}
