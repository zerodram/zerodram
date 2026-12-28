// scan: how long the search in the index takes, as it is (records of 32 tokens, rows of 128 bytes) and with panels that lie one after the other.
#include "unroll.hpp"
#include "quads.hpp"
#include "map.hpp"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <memory>
#include <random>
#include <thread>
#include <sys/sysctl.h>
#include <pthread/qos.h>
using namespace zd;
double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
struct Panel { int8_t key[32][32][4]; float scale[32]; };
inline void scores(const Panel& k, const int8_t* code, const float* own, float* o) {
    for (int h = 0; h < 2; h++) {
        int32x4_t s[4][4];
        for (auto& a : s) for (auto& b : a) b = vdupq_n_s32(0);
        const int8_t* x = k.key[0][0] + 64 * h;
        for (int d = 0; d < 128; d += 16) {
            const int8x16_t q[4] = {vld1q_s8(code + d), vld1q_s8(code + 128 + d), vld1q_s8(code + 256 + d), vld1q_s8(code + 384 + d)};
            const auto quad = [&]<int E>() {
                const int8x16_t v[4] = {vld1q_s8(x), vld1q_s8(x + 16), vld1q_s8(x + 32), vld1q_s8(x + 48)};
                UNROLL
                for (int j = 0; j < 4; j++) {
                    s[j][0] = vdotq_laneq_s32(s[j][0], v[0], q[j], E);
                    s[j][1] = vdotq_laneq_s32(s[j][1], v[1], q[j], E);
                    s[j][2] = vdotq_laneq_s32(s[j][2], v[2], q[j], E);
                    s[j][3] = vdotq_laneq_s32(s[j][3], v[3], q[j], E);
                }
                x += 128;
            };
            quad.template operator()<0>(); quad.template operator()<1>(); quad.template operator()<2>(); quad.template operator()<3>();
        }
        for (int c = 0; c < 4; c++) {
            const float32x4_t scale = vld1q_f32(k.scale + 16 * h + 4 * c);
            float32x4_t v = vdupq_n_f32(0);
            for (int j = 0; j < 4; j++) v = vaddq_f32(v, vmulq_f32(vcvtq_f32_s32(vmaxq_s32(s[j][c], vdupq_n_s32(0))), vmulq_n_f32(scale, own[j])));
            vst1q_f32(o + 16 * h + 4 * c, v);
        }
    }
}
struct Top {
    int most; std::vector<uint64_t> all; size_t n = 0; int32_t low = -1;
    void begin(int m) { most = m; all.resize(size_t(4 * m + 64)); n = 0; low = -1; }
    void trim() { if (n <= size_t(most)) return; std::nth_element(all.begin(), all.begin() + most - 1, all.begin() + ptrdiff_t(n), std::greater<>()); n = size_t(most); low = int32_t(all[n - 1] >> 32); }
    void add(const float* v, int first) { // 32 scores
        const int32x4_t t = vdupq_n_s32(low); uint32x4_t any = vdupq_n_u32(0);
        for (int i = 0; i < 32; i += 4) any = vorrq_u32(any, vcgtq_s32(vreinterpretq_s32_f32(vld1q_f32(v + i)), t));
        if (!vmaxvq_u32(any)) return;
        for (int i = 0; i < 32; i++) { int32_t b; std::memcpy(&b, v + i, 4); all[n] = uint64_t(uint32_t(b)) << 32 | uint32_t(~uint32_t(first + i)); n += b > low; }
        if (n > size_t(4 * most)) trim();
    }
};
int main(int, char** v) {
    const int T = std::atoi(v[1]), groups = T / 4, reach = 512; std::mt19937 g(1);
    // as it is: 10 layers in records of 344,064 bytes
    std::vector<std::unique_ptr<Map>> rec; for (int b = 0; b < T / 32; b++) rec.push_back(std::make_unique<Map>(344064));
    std::vector<Panel> panel(size_t(groups / 32)); std::normal_distribution<float> n(0, 40);
    for (int k = 0; k < groups; k++) { int8_t x[128]; for (auto& i : x) i = int8_t(std::clamp(n(g), -127.f, 127.f)); int8_t* to = reinterpret_cast<int8_t*>(rec[size_t(k / 8)]->p + 33280 + k % 8 * 128); std::memcpy(to, x, 128); const float s = 1 + float(g() % 1000) / 1000;
        reinterpret_cast<float*>(rec[size_t(k / 8)]->p + 33280 + 1024)[k % 8] = s; for (int d = 0; d < 32; d++) std::memcpy(panel[size_t(k / 32)].key[d][k % 32], x + 4 * d, 4); panel[size_t(k / 32)].scale[k % 32] = s; }
    int8_t code[512]; for (auto& i : code) i = int8_t(std::clamp(n(g), -127.f, 127.f)); float own[4] = {.1f, .2f, .3f, .15f};
    std::vector<int> a(size_t(reach + 0)), b;
    double t = 0, u = 0; Best find; std::vector<float> score(size_t(groups + 8)); Map other(64 << 20);
    for (int k = 0; k < 20; k++) {
        std::memset(other.p, k, other.n); // the rest of a pass in between: nothing of the index is in a cache
        double x = now();
        for (int i = 0; i < groups; i += 8) { int32_t s[32]; const uint8_t* p = rec[size_t(i / 8)]->p + 33280; eight_scores<4>(reinterpret_cast<const int8_t*>(p), code, s);
            for (int d = 0; d < 8; d += 4) { const float32x4_t scale = vld1q_f32(reinterpret_cast<const float*>(p + 1024) + d); float32x4_t w = vdupq_n_f32(0);
                for (int j = 0; j < 4; j++) w = vaddq_f32(w, vmulq_f32(vcvtq_f32_s32(vmaxq_s32(vld1q_s32(s + j * 8 + d), vdupq_n_s32(0))), vmulq_n_f32(scale, own[j]))); vst1q_f32(&score[size_t(i + d)], w); } }
        find(score.data(), groups, reach, a.data()); t += now() - x;
        std::memset(other.p, k, other.n); x = now();
        Top top; top.begin(reach); float w[32]; for (int i = groups / 32; i--;) { scores(panel[size_t(i)], code, own, w); top.add(w, 32 * i); }
        top.trim(); b.clear(); for (size_t i = 0; i < top.n; i++) b.push_back(int(~uint32_t(top.all[i]))); std::sort(b.begin(), b.end()); u += now() - x;
    }
    std::printf("%d tokens: now %.3f ms, panels %.3f ms, the same groups: %s\n", T, t / 20 * 1e3, u / 20 * 1e3, a == b ? "yes" : "NO");
    // 256 rows, 8 at a time, 10 threads
    std::vector<int8_t> many(256 * 512); for (auto& i : many) i = int8_t(std::clamp(n(g), -127.f, 127.f)); std::atomic<int> next{0}; const double x = now(); std::vector<std::thread> th; std::atomic<uint64_t> sum{0};
    for (int k = 0; k < 10; k++) th.emplace_back([&] { pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED, 0); std::vector<Top> top(8); float w[32];
        for (int r; (r = next.fetch_add(8)) < 256;) { for (auto& i : top) i.begin(reach); for (int to = groups / 32; to > 0; to -= 16) for (int j = 0; j < 8; j++) for (int i = to; i-- > std::max(0, to - 16);) { scores(panel[size_t(i)], &many[size_t(r + j) * 512], own, w); top[size_t(j)].add(w, 32 * i); } for (auto& i : top) { i.trim(); sum += i.all[0]; } } });
    for (auto& i : th) i.join();
    std::printf("256 rows with 10 threads: %.2f ms, %.4f ms for a row and layer\n", (now() - x) * 1e3, (now() - x) * 1e3 / 256);
}
