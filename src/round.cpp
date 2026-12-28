// Offline part of the compressor: rounds a matrix with error feedback over its inputs and a trellis over its outputs.
#include "joint.hpp"
#include "zerodram.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <thread>
#include <vector>

namespace {
constexpr int C = 32, S = 16; // columns of a panel, states

// The columns of a panel are visited in the order 0 4 8 .. 28 1 5 .. 31, as a circle. Integer y has the low bits Q=y&1
// and P=y>>1&1, and P[i] = Q[i-1] ^ Q[i+2] ^ Q[i+3] is not free, so it costs no space. The best such integers are 1.06
// dB closer to the real values than plain rounding at the same rate. The search is exhaustive: bit j of a state is
// Q[i+2-j], one lane per starting state, and a path must end in the state where it started.
struct Trellis {
    uint8_t label[S][2];
    uint16x8_t dec[C][S][2];

    Trellis() {
        for (int s = 0; s < S; s++)
            for (int q = 0; q < 2; q++) label[s][q] = uint8_t(2 * ((s >> 3 ^ s ^ q) & 1) + (s >> 2 & 1));
    }

    // Both in the order of the columns.
    void run(const float* t, int32_t* y) {
        for (int i = 0; i < C; i++) {
            const int c = 4 * (i % 8) + i / 8;
            for (int l = 0; l < 4; l++) {
                const int32_t z = int32_t(std::lrint((t[c] - float(l)) * .25f)) * 4 + l;
                const float d = t[c] - float(z);
                v[i][l] = z;
                e[i][l] = uint16_t(d * d * 1024.f + .5f);
            }
        }
        search(y);
    }

    // The integers stay in low..high, with at least four of them.
    void run(const float* t, int32_t* y, int32_t low, int32_t high) {
        for (int i = 0; i < C; i++) {
            const int c = 4 * (i % 8) + i / 8;
            for (int l = 0; l < 4; l++) {
                const int32_t z = std::clamp(int32_t(std::lrint((t[c] - float(l)) * .25f)) * 4 + l, low + ((l - low) & 3), high - ((high - l) & 3));
                const float d = t[c] - float(z);
                v[i][l] = z;
                e[i][l] = uint16_t(std::min(d * d * 512.f, 20000.f));
            }
        }
        search(y);
    }

private:
    uint16_t e[C][4]; // the errors of the four candidates of every place
    int32_t v[C][4];

    void search(int32_t* y) {
        uint16x8_t m[2][S][2];
        alignas(16) uint16_t start[S][S];
        for (int s = 0; s < S; s++)
            for (int j = 0; j < S; j++) start[s][j] = s == j ? 0 : 60000;
        std::memcpy(m[0], start, sizeof start);
        for (int i = 0; i < C; i++) {
            auto &o = m[i & 1], &w = m[~i & 1];
            for (int s = 0; s < S; s++) {
                const int a = s >> 1, b = a | S / 2, q = s & 1;
                const uint16x8_t ea = vdupq_n_u16(e[i][label[a][q]]), eb = vdupq_n_u16(e[i][label[b][q]]);
                for (int h = 0; h < 2; h++) {
                    const uint16x8_t x = vqaddq_u16(o[a][h], ea), z = vqaddq_u16(o[b][h], eb);
                    w[s][h] = vminq_u16(x, z);
                    dec[i][s][h] = vcgtq_u16(x, z);
                }
            }
            uint16x8_t least = w[0][0]; // is taken from all, so that nothing overflows
            for (int s = 0; s < S; s++) least = vminq_u16(least, vminq_u16(w[s][0], w[s][1]));
            const uint16x8_t down = vdupq_n_u16(vminvq_u16(least));
            for (int s = 0; s < S; s++)
                for (int h = 0; h < 2; h++) w[s][h] = vsubq_u16(w[s][h], down);
        }
        uint16_t end[S][S];
        std::memcpy(end, m[C & 1], sizeof end);
        int s = 0;
        for (int j = 1; j < S; j++)
            if (end[j][j] < end[s][s]) s = j;
        const int lane = s;
        for (int i = C - 1; i >= 0; i--) {
            const int q = s & 1, p = (s >> 1) | (reinterpret_cast<const uint16_t*>(dec[i][s])[lane] ? S / 2 : 0);
            y[4 * (i % 8) + i / 8] = v[i][label[p][q]];
            s = p;
        }
    }
};

constexpr int B = 64; // inputs whose errors are passed on together

// Takes the errors E [B][w] of the inputs s..e-1 from the columns lo..lo+w-1 of the inputs l that follow. The first loop is for those
// among them, after input i.
void after(float* W, int n, int k, const float* U, const float* E, int lo, int w, int s, int e, int i) {
    const float* d = E + size_t(i - s) * size_t(w);
    for (int l = i + 1; l < e; l++) {
        float* y = W + size_t(l) * size_t(n) + lo;
        const float h = U[size_t(i) * size_t(k) + size_t(l)];
        for (int j = 0; j < w; j += 4) vst1q_f32(y + j, vfmsq_n_f32(vld1q_f32(y + j), vld1q_f32(d + j), h));
    }
}

void beyond(float* W, int n, int k, const float* U, const float* E, int lo, int w, int s, int e) {
    for (int l = e; l < k; l++) {
        float* y = W + size_t(l) * size_t(n) + lo;
        for (int i = s; i < e; i += 4) {
            const float *h = U + size_t(i) * size_t(k) + size_t(l), *d = E + size_t(i - s) * size_t(w);
            const float h0 = h[0], h1 = h[k], h2 = h[2 * size_t(k)], h3 = h[3 * size_t(k)];
            for (int j = 0; j < w; j += 4) {
                float32x4_t t = vld1q_f32(y + j);
                t = vfmsq_n_f32(t, vld1q_f32(d + j), h0);
                t = vfmsq_n_f32(t, vld1q_f32(d + w + j), h1);
                t = vfmsq_n_f32(t, vld1q_f32(d + 2 * w + j), h2);
                vst1q_f32(y + j, vfmsq_n_f32(t, vld1q_f32(d + 3 * w + j), h3));
            }
        }
    }
}

// Columns are independent of each other.
template <class Fn> void share(int n, int threads, Fn&& part) {
    const int T = std::clamp(threads, 1, n / C);
    std::vector<std::thread> v;
    for (int t = 1; t < T; t++) v.emplace_back(part, n / C * t / T * C, n / C * (t + 1) / T * C);
    part(0, n / C / T * C);
    for (auto& t : v) t.join();
}
} // namespace

// W [k][n]: real weights; on return the values that were rounded, feedback included. U [k][k]: upper factor of the
// inverse covariance of the inputs. a, c: units of the inputs and outputs. q: integers, W ~ q*a*c.
extern "C" void zd_round(float* W, int k, int n, const float* U, const float* a, const float* c, int threads,
                         int16_t* q) {
    share(n, threads, [&](int lo, int hi) {
        const int w = hi - lo;
        std::vector<float> E(size_t(B) * size_t(w));
        Trellis trellis;
        for (int s = 0; s < k; s += B) {
            const int e = std::min(k, s + B);
            for (int i = s; i < e; i++) {
                float *x = W + size_t(i) * size_t(n) + lo, *d = E.data() + size_t(i - s) * size_t(w);
                int16_t* o = q + size_t(i) * size_t(n) + lo;
                const float f = 1.f / U[size_t(i) * size_t(k) + size_t(i)];
                for (int p = 0; p < w; p += C) {
                    float t[C];
                    int32_t y[C];
                    for (int j = 0; j < C; j++) t[j] = x[p + j] / (a[i] * c[lo + p + j]);
                    trellis.run(t, y);
                    for (int j = 0; j < C; j++) {
                        o[p + j] = int16_t(y[j]);
                        d[p + j] = (x[p + j] - float(y[j]) * (a[i] * c[lo + p + j])) * f;
                    }
                }
                after(W, n, k, U, E.data(), lo, w, s, e, i);
            }
            beyond(W, n, k, U, E.data(), lo, w, s, e);
        }
    });
}

// The same, but the numbers are the t*(2y+1) of a grid, W ~ q*c, and every block of 4 inputs x 32 columns gets the bits of y and the t
// whose error and size together cost least. What lies beyond their range is cut off, and the inputs that follow make up for it as
// well. price: how much error a bit is worth, 1 for that of a number with t = 2. least, most: bits. joint: the blocks have all their
// bits, see joint.hpp, so there is no trellis. kind [k/4][n/32]: bits + 16*(t-2).
extern "C" void zd_settle(float* W, int k, int n, const float* U, const float* c, float price, int least, int most, int joint, int threads,
                          int16_t* q, uint8_t* kind) {
    const auto diagonal = [&](int i) { return U[size_t(i) * size_t(k) + size_t(i)]; };
    double all = 0;
    for (int i = 0; i < k; i++) all -= 2 * std::log(double(diagonal(i)));
    // The mean squared error of numbers that are not cut off, over t^2.
    const float even = joint ? 1 / 3.f : 1.0445f, bit = price * 4 * even * float(std::exp(all / k));
    share(n, threads, [&](int lo, int hi) {
        const int w = hi - lo;
        std::vector<float> E(size_t(B) * size_t(w)), back(static_cast<size_t>(w));
        for (int j = 0; j < w; j++) back[size_t(j)] = 1 / c[lo + j];
        Trellis trellis;
        for (int s = 0; s < k; s += B) {
            const int e = std::min(k, s + B);
            for (int g = s; g < e; g += 4) {
                uint8_t* const own = kind + size_t(g / 4) * size_t(n / C) + size_t(lo / C);
                float weight[4];
                for (int i = 0; i < 4; i++) weight[i] = 1 / (diagonal(g + i) * diagonal(g + i));
                for (int p = 0; p < w; p += C) {
                    float32x4_t a[4][8];
                    for (int i = 0; i < 4; i++)
                        for (int j = 0; j < C; j += 4)
                            a[i][j / 4] = vabsq_f32(vmulq_f32(vld1q_f32(W + size_t(g + i) * size_t(n) + lo + p + j), vld1q_f32(&back[size_t(p + j)])));
                    float best = INFINITY;
                    for (int x = 0; x < zd::KINDS; x++) {
                        const auto [b, t] = joint ? zd::Joint::kind(x) : zd::KIND[x];
                        if (b < std::max(least, 1) || b > most) continue;
                        const float32x4_t limit = vdupq_n_f32(float(t * (1 << b))), none = vdupq_n_f32(0);
                        float cost = bit * float(128 * (joint ? b : b - 1) + 8);
                        for (int i = 0; i < 4; i++) {
                            float32x4_t over = none;
                            for (const float32x4_t& v : a[i]) {
                                const float32x4_t z = vmaxq_f32(vsubq_f32(v, limit), none);
                                over = vfmaq_f32(over, z, z);
                            }
                            cost += weight[i] * (vaddvq_f32(over) + C * even * float(t * t));
                        }
                        if (cost < best) {
                            best = cost;
                            own[p / C] = uint8_t(b + 16 * (t - 2));
                        }
                    }
                }
                for (int i = g; i < g + 4; i++) {
                    float *x = W + size_t(i) * size_t(n) + lo, *d = E.data() + size_t(i - s) * size_t(w);
                    int16_t* o = q + size_t(i) * size_t(n) + lo;
                    const float f = 1.f / diagonal(i);
                    for (int p = 0; p < w; p += C) {
                        const int t = 2 + (own[p / C] >> 4), half = 1 << ((own[p / C] & 15) - 1);
                        float v[C];
                        int32_t y[C];
                        for (int j = 0; j < C; j++) v[j] = (x[p + j] * back[size_t(p + j)] / float(t) - 1) * .5f;
                        if (joint)
                            for (int j = 0; j < C; j++) y[j] = int32_t(std::clamp(std::lrint(v[j]), long(-half), long(half - 1)));
                        else
                            trellis.run(v, y, -half, half - 1);
                        for (int j = 0; j < C; j++) {
                            o[p + j] = int16_t(t * (2 * y[j] + 1));
                            d[p + j] = (x[p + j] - float(o[p + j]) * c[lo + p + j]) * f;
                        }
                    }
                    after(W, n, k, U, E.data(), lo, w, s, e, i);
                }
            }
            beyond(W, n, k, U, E.data(), lo, w, s, e);
        }
    });
}
