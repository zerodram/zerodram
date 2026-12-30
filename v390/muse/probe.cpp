// probe MODEL [LAYERS]: the products of the matrices of a file with the kernels of this processor beside plain sums
#include "grid.hpp"
#include "model.hpp"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>
using namespace zd;
int main(int argc, char** argv) {
    zd_model* m = zd_open(argv[1], 0, 0, 0);
    if (!m) return printf("%s\n", zd_error()), 1;
    printf("kernels: %s\n", m->isa->name);
    std::mt19937 dice(1);
    const Isa *fast = m->isa, *plain = scalar_isa();
    const int layers = argc > 2 ? atoi(argv[2]) : 1;
    for (int l = 0; l < layers && l < int(m->l.size()); l++)
        for (int i = 0; i < 4; i++) {
            const Tree& t = m->l[size_t(l)].m[i].t;
            const size_t K = size_t(t.k);
            std::vector<int8_t> x(8 * K), rest(8 * K), first(K * 32), second(K * 32);
            std::vector<int32_t> sum(8 * K / 4), column(32);
            std::vector<uint16_t> list(K / 4 + 1);
            std::vector<int16_t> w(32 * K);
            std::vector<uint8_t> code(32 * K), packed(32 * K);
            for (auto& v : x) v = int8_t(int(dice() % 255) - 127);
            for (size_t g = 0; g < sum.size(); g++) sum[g] = x[4 * g] + x[4 * g + 1] + x[4 * g + 2] + x[4 * g + 3];
            for (auto& v : code) v = uint8_t(dice());
            Row row[8];
            for (size_t r = 0; r < 8; r++) row[r] = {&x[r * K], &rest[r * K], &sum[r * K / 4]};
            int bad[4] = {}, most = 0, tiles[2] = {}, digits = 0;
            double largest = 0;
            for (int p = 0; p < t.panels; p++) {
                grid_rows(t, p, 0, 32, w.data());
                int32_t want[8][32], acc[8 * 32];
                for (size_t r = 0; r < 8; r++)
                    for (size_t c = 0; c < 32; c++) {
                        int64_t s = 0, a = 0;
                        for (size_t k = 0; k < K; k++) s += int64_t(x[r * K + k]) * w[c * K + k], a += std::abs(w[c * K + k]);
                        want[r][c] = int32_t(s);
                        largest = std::max(largest, double(a) * 255);
                    }
                for (auto v : w) most = std::max(most, std::abs(int(v)));
                const int n[4] = {1, 2, 4, 8};
                for (int j = 0; j < 4; j++) {
                    grid_dot(t, p, n[j], row, acc);
                    bad[j] += std::memcmp(acc, want, size_t(n[j]) * 128) != 0;
                }
                digits += grid_unfold(t, p, first.data(), column.data(), list.data(), second.data());
                const Isa* isa[2] = {fast, plain};
                for (int j = 0; j < 2; j++) {
                    int32_t got[32 * 32], right[32 * 32];
                    isa[j]->pack(code.data(), 32, K, packed.data());
                    isa[j]->tiles(packed.data(), 32, K, first.data(), 1, got);
                    for (size_t r = 0; r < 32; r++)
                        for (size_t c = 0; c < 32; c++) {
                            int64_t s = 0;
                            for (size_t k = 0; k < K; k++) s += int64_t(int(code[r * K + k]) - isa[j]->bias) * first[(k / 4 * 32 + c) * 4 + k % 4];
                            right[r * 32 + c] = int32_t(s);
                        }
                    tiles[j] += std::memcmp(got, right, sizeof got) != 0;
                }
            }
            printf("layer %d matrix %d: %d inputs, %d panels, largest number %d, 255 times the sum of a column %.2f of 2^31, blocks with two digits %d | wrong panels with 1, 2, 4, 8 rows %d %d %d %d | "
                   "unpacked: wrong %d, plain %d\n", l, i, t.k, t.panels, most, largest / 2147483648., digits, bad[0], bad[1], bad[2], bad[3], tiles[0], tiles[1]);
            fflush(stdout);
        }
    zd_close(m);
}
