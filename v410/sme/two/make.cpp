// Makes planes of a grid, slowly.
#include "planes.hpp"
#include "grid.hpp"
#include "joint.hpp"
#include "model.hpp"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <sys/mman.h>
namespace pl {
static uint32_t hilbert(const int* c, int n, int bits) { // Skilling
    uint32_t x[8]; for (int i = 0; i < n; i++) x[i] = uint32_t(c[i]);
    const uint32_t M = 1u << (bits - 1);
    for (uint32_t q = M; q > 1; q >>= 1) { const uint32_t p = q - 1; for (int i = 0; i < n; i++) if (x[i] & q) x[0] ^= p; else { const uint32_t t = (x[0] ^ x[i]) & p; x[0] ^= t; x[i] ^= t; } }
    for (int i = 1; i < n; i++) x[i] ^= x[i - 1];
    uint32_t t = 0; for (uint32_t q = M; q > 1; q >>= 1) if (x[n - 1] & q) t ^= q - 1;
    for (int i = 0; i < n; i++) x[i] ^= t;
    uint32_t h = 0; for (int b = bits - 1; b >= 0; b--) for (int i = 0; i < n; i++) h = h << 1 | (x[i] >> b & 1);
    return h;
}
bool make(const zd::Tree& t, Planes& o, uint8_t* place) {
    const int G = t.k / 4, S = (G + 7) / 8;
    o.k = t.k; o.sets = S; o.whole = t.joint; o.data = place;
    o.mask.push_back(0);
    size_t at = 0;
    std::vector<int16_t> w(size_t(t.k) * 32);
    for (int p0 = 0; p0 < t.panels; p0 += SHARE) {
        std::vector<uint8_t> bits(size_t(SHARE * G), 0), by(size_t(SHARE * G), 0);
        for (int q = 0; q < SHARE && p0 + q < t.panels; q++) {
            const auto f = [&]<int B, int T>(int first, const uint8_t* group, int n, const uint8_t*) { for (int i = 0; i < n; i++) bits[size_t(q * G + first + group[i])] = B, by[size_t(q * G + first + group[i])] = T; };
            if (t.joint) zd::blocks<zd::Joint>(t, p0 + q, f); else zd::blocks<zd::Grid>(t, p0 + q, f);
        }
        std::vector<int> order(static_cast<size_t>(G));
        std::iota(order.begin(), order.end(), 0);
        std::vector<uint32_t> h(static_cast<size_t>(G));
        for (int g = 0; g < G; g++) { int x[4]; for (int q = 0; q < 4; q++) x[q] = bits[size_t(q * G + g)]; h[size_t(g)] = hilbert(x, 4, 4); }
        std::stable_sort(order.begin(), order.end(), [&](int a, int b) { return h[size_t(a)] < h[size_t(b)]; });
        for (int i = 0; i < 8 * S; i++) o.list.push_back(uint16_t(i < G ? order[size_t(i)] : G));
        for (int q = 0; q < SHARE && p0 + q < t.panels; q++) {
            zd::grid_rows(t, p0 + q, 0, 32, w.data());
            Panel a{};
            std::vector<uint32_t> three(size_t(S), 0), some(size_t(S), 0);
            std::vector<int> most(size_t(S), 0);
            bool holes = false;
            for (int s = 0; s < S; s++) {
                for (int j = 0; j < 8 && 8 * s + j < G; j++) {
                    const size_t g = size_t(q * G + order[size_t(8 * s + j)]);
                    const uint32_t m = 15u << (4 * SLOT[j]);
                    if (by[g] == 3) three[size_t(s)] |= m;
                    if (bits[g]) some[size_t(s)] |= m; else holes = true;
                    most[size_t(s)] = std::max<int>(most[size_t(s)], bits[g]);
                }
                if (most[size_t(s)] == 1 && !o.whole) return puts("one bit"), false;
            }
            std::vector<int> turn;
            for (int B = 1; B <= MOST; B++) for (int s = 0; s < S; s++) if (most[size_t(s)] == B) turn.push_back(s);
            a.set = uint32_t(o.set.size()); for (int s : turn) o.set.push_back(uint16_t(s));
            a.three = uint32_t(o.mask.size()); for (int s : turn) o.mask.push_back(three[size_t(s)]);
            if (holes) { a.some = uint32_t(o.mask.size()); for (int s : turn) o.mask.push_back(some[size_t(s)]); }
            a.data = uint32_t(at / 128);
            int64_t fix[2][32] = {};
            for (int high = 0; high < 2; high++) {
                for (int s : turn) {
                    const int B = most[size_t(s)], planes = high ? B - LOW : std::min(B, LOW);
                    if (planes <= 0) continue;
                    (high ? a.more : a.count)[planes]++;
                    uint32_t word[13][32] = {};
                    for (int j = 0; j < 8 && 8 * s + j < G; j++) {
                        const int g = order[size_t(8 * s + j)], T = by[size_t(q * G + g)];
                        if (!T) continue;
                        for (int c = 0; c < 32; c++) for (int d = 0; d < 4; d++) {
                            const int v = w[size_t(c) * size_t(t.k) + size_t(4 * g + d)] / T, y = (v - 1) / 2 + (v - 1 < 0 && (v - 1) % 2 ? -1 : 0), u = y ^ 1 << (B - 1);
                            const int r = c / 4 + 8 * (c % 4); // place in the circle
                            for (int k = 0; k < B; k++) word[k][r] |= uint32_t(u >> k & 1) << (4 * SLOT[j] + d);
                        }
                    }
                    if (!o.whole) for (int r = 0; r < 32; r++) {
                        uint32_t v = word[0][(r + 31) % 32] ^ word[0][(r + 2) % 32] ^ word[0][(r + 3) % 32];
                        if (B == 2) v = ~v;
                        if ((v ^ word[1][r]) & some[size_t(s)]) return printf("parity, %d bits\n", B), false;
                        word[1][r] = v; // also where nothing is
                    }
                    for (int k = high ? LOW : 0; k < (high ? B : std::min(B, LOW)); k++) {
                        for (int r = 0; r < 32; r++) fix[high][r] += int64_t(32 - __builtin_popcount(word[k][r])) << (k == 12);
                        if (k == 1 && !o.whole) continue;
                        uint32_t e[32];
                        for (int r = 0; r < 32; r++) e[r / 2 + (r & 1 ? 16 : 0)] = word[k][r];
                        std::memcpy(place + at, e, 128);
                        at += 128;
                    }
                }
            }
            for (int r = 0; r < 32; r++) a.fix[r / 2 + (r & 1 ? 16 : 0)] = int32_t(fix[0][r]), a.more_fix[r / 2 + (r & 1 ? 16 : 0)] = int32_t(fix[1][r]);
            for (uint16_t c : a.more) a.high += c;
            o.panel.push_back(a);
        }
    }
    o.bytes = at;
    return true;
}
} // namespace pl
