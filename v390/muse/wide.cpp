// wide: products of 32 rows with a panel of many inputs, most weights small and some large
#include "kernels.hpp"
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>
using namespace zd;
int main() {
    const Isa* isa = neon_isa();
    printf("kernels: %s\n", isa->name);
    std::mt19937 dice(1);
    for (size_t K : {8192, 16384, 19968, 32768}) {
        std::vector<int8_t> w(K * 32);
        std::vector<uint8_t> x(32 * K), xp(32 * K);
        for (size_t g = 0; g < K / 4; g++) {
            const int most = dice() % 20 ? 7 : 120;
            for (size_t i = 0; i < 128; i++) w[128 * g + i] = int8_t(int(dice() % unsigned(2 * most + 1)) - most);
        }
        for (auto& v : x) v = uint8_t(dice());
        std::vector<int32_t> got(1024), want(1024);
        isa->pack(x.data(), 32, K, xp.data());
        isa->tiles(xp.data(), 32, K, w.data(), 1, got.data());
        for (size_t r = 0; r < 32; r++)
            for (size_t c = 0; c < 32; c++)
                for (size_t k = 0; k < K; k++) want[32 * r + c] += (int(x[r * K + k]) - isa->bias) * w[(k / 4 * 32 + c) * 4 + k % 4];
        int bad = 0;
        for (size_t i = 0; i < 1024; i++) bad += got[i] != want[i];
        printf("%zu inputs: %d of 1024 numbers wrong\n", K, bad);
        fflush(stdout);
    }
}
