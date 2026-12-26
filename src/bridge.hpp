// The way from the passes to the neural engine: memory for inputs, weights and results that both share, and a thread that waits for
// the engine while the others prepare the next product. Products are cut into pieces that suit it.
#pragma once
#include "model.hpp"
#include "neural.hpp"
#include <cmath>
#include <condition_variable>
#include <cstdlib>
#include <deque>
#include <dlfcn.h>
#include <map>
#include <mutex>
#include <thread>
#include <tuple>

namespace zd {
class Bridge {
public:
    using Sheet = Neural::Sheet;
    static constexpr int BLOCK = 1024, INNER = 2048, OUTER = 129; // most rows, inputs and panels of a product
    static constexpr int LEAST = 256;                             // rows of a pass that are worth it
    enum Role { INPUTS, WEIGHTS, RESULTS, ROWS, FIRST, BACK, SCALE, SHIFT, MEAN, SECOND, SUMS };

    // Null if there is none.
    static std::shared_ptr<Bridge> make() {
        const char* path = std::getenv("ZERODRAM_NEURAL");
        void* const p = path ? dlopen(path, RTLD_NOW | RTLD_LOCAL) : nullptr;
        const auto f = p ? reinterpret_cast<decltype(zd_neural)*>(dlsym(p, "zd_neural")) : nullptr;
        Neural* const n = f ? f() : nullptr;
        return n ? std::make_shared<Bridge>(n) : nullptr;
    }

    explicit Bridge(Neural* n) : engine(n), thread([this] { serve(); }) {}

    ~Bridge() {
        {
            std::lock_guard<std::mutex> g(lock);
            over = true;
        }
        change.notify_all();
        thread.join();
    }

    // The same memory for the same question.
    const Sheet& sheet(int role, int index, int high, int wide) {
        std::lock_guard<std::mutex> g(memory);
        Sheet& s = sheets[{role, index, high, wide}];
        if (const char* const e = s.p ? nullptr : engine->sheet(high, wide, s)) fail(e);
        return s;
    }

    // Rows of a program for so many.
    static int height(int count) {
        int r = 64;
        while (r < count) r *= 2;
        return r;
    }

    static float16_t* row(const Sheet& s, int r) { return static_cast<float16_t*>(s.p) + size_t(r) * s.stride; }

    // Starts a job, and waits for the one with this number.
    int64_t start(std::function<const char*(Neural&)> f) {
        std::lock_guard<std::mutex> g(lock);
        queue.push_back(std::move(f));
        change.notify_all();
        return ++asked;
    }
    void finish(int64_t number) {
        std::unique_lock<std::mutex> g(lock);
        change.wait(g, [&] { return done >= number; });
        if (wrong) fail(wrong);
    }
    bool ready(int64_t number) {
        std::lock_guard<std::mutex> g(lock);
        return done >= number;
    }
    // Waits for all jobs. After a failure the next text goes another way.
    void settle() {
        std::unique_lock<std::mutex> g(lock);
        change.wait(g, [&] { return done == asked; });
    }
    bool good() {
        std::lock_guard<std::mutex> g(lock);
        return !wrong;
    }

    // Gives the memory of all sheets back.
    void clear() {
        settle();
        std::lock_guard<std::mutex> g(memory);
        for (auto& i : sheets) engine->forget(i.second);
        sheets.clear();
        x.clear();
    }

    // The inputs of the next product, [n][k].
    void inputs(int n, int k) {
        inner = k;
        parts = (k + INNER - 1) / INNER;
        grow.resize(size_t(n));
        x.clear();
        for (int r = 0; r < n; r += BLOCK)
            for (int j = 0; j < parts; j++)
                x.push_back(&sheet(INPUTS, int(x.size()), height(std::max(LEAST, std::min(BLOCK, n - r))), std::min(INNER, k - j * INNER)));
    }
    // Half precision ends at 65504, and some rows have larger numbers. So every one is multiplied with a power of two that makes
    // its largest number 4 to 8, and what comes out is divided by it.
    static float size(const float* v, int count) {
        float32x4_t m = vdupq_n_f32(0);
        for (int d = 0; d < count; d += 4) m = vmaxnmq_f32(m, vabsq_f32(vld1q_f32(v + d)));
        int e = 3;
        if (const float most = vmaxnmvq_f32(m); most > 0) std::frexp(most, &e);
        return std::ldexp(1.f, e - 3);
    }
    static void half(const float* v, int count, float by, float16_t* o) {
        for (int d = 0; d < count; d += 8)
            vst1q_f16(o + d, vcombine_f16(vcvt_f16_f32(vmulq_n_f32(vld1q_f32(v + d), by)), vcvt_f16_f32(vmulq_n_f32(vld1q_f32(v + d + 4), by))));
    }
    void put(int r, const float* v) {
        const float s = grow[size_t(r)] = size(v, inner);
        for (int j = 0; j < parts; j++)
            half(v + j * INNER, std::min(INNER, inner - j * INNER), 1 / s, row(*x[size_t(r / BLOCK * parts + j)], r % BLOCK));
    }
    // Row r of them once more.
    void get(int r, float16_t* o) const {
        for (int j = 0; j < parts; j++)
            std::memcpy(o + j * INNER, row(*x[size_t(r / BLOCK * parts + j)], r % BLOCK), size_t(std::min(INNER, inner - j * INNER)) * 2);
    }

    static constexpr float DIGITS = 4096; // weights are divided by it

    // A power of two for a column whose weights have this sum of squares. Times it the sum is 16 to 64. So no result is too large
    // for half precision, with inputs up to 8, and none is so small that it loses digits.
    static float level(float squares) {
        int e;
        std::frexp(squares, &e);
        return squares > 0 ? std::ldexp(1.f, (6 - e) >> 1) : 1.f;
    }
    // The same for the columns of the unfolded panel of a, whose weights are divided by DIGITS.
    static void levels(const Arena& a, int k, float16_t* by) {
        for (int c = 0; c < R; c += 4) {
            int32x4_t one = vdupq_n_s32(0), both = one, two = one;
            for (int g = 0; g < k / 4; g++) {
                const int8x16_t v = vld1q_s8(a.panel + 128 * g + 4 * c);
                one = vdotq_s32(one, v, v);
            }
            for (int i = 0; i < a.two; i++) {
                const int8x16_t v = vld1q_s8(a.panel + 128 * a.list[i] + 4 * c), u = vld1q_s8(a.second + size_t(i) * 128 + 4 * c);
                both = vdotq_s32(both, v, u);
                two = vdotq_s32(two, u, u);
            }
            float32x4_t s = vfmaq_n_f32(vfmaq_n_f32(vcvtq_f32_s32(one), vcvtq_f32_s32(both), 256), vcvtq_f32_s32(two), 16384);
            float o[4];
            vst1q_f32(o, vmulq_n_f32(s, 1 / (DIGITS * DIGITS)));
            for (int j = 0; j < 4; j++) by[c + j] = float16_t(level(o[j]));
        }
    }

    // The unfolded panel of a, its columns times `by`. to(input, o): where the 32 numbers go, two times 16.
    template <class To> static void spread(const Arena& a, int k, const float16_t* by, To&& to) {
        float16x8_t f[4];
        for (int i = 0; i < 4; i++) f[i] = vld1q_f16(by + 8 * i);
        const auto group = [&](int g, const int8_t* more) {
            float16_t* o[4][2];
            for (int j = 0; j < 4; j++) to(4 * g + j, o[j]);
            for (int h = 0; h < 2; h++) {
                const int8x16x4_t v = vld4q_s8(a.panel + 128 * g + 64 * h), u = more ? vld4q_s8(more + 64 * h) : v;
                for (int j = 0; j < 4; j++) {
                    int16x8_t lo = vmovl_s8(vget_low_s8(v.val[j])), hi = vmovl_high_s8(v.val[j]);
                    if (more) {
                        lo = vaddq_s16(lo, vshll_n_s8(vget_low_s8(u.val[j]), 7));
                        hi = vaddq_s16(hi, vshll_n_s8(vget_high_s8(u.val[j]), 7));
                    }
                    vst1q_f16(o[j][h], vmulq_f16(vcvtq_n_f16_s16(lo, 12), f[2 * h]));
                    vst1q_f16(o[j][h] + 8, vmulq_f16(vcvtq_n_f16_s16(hi, 12), f[2 * h + 1]));
                }
            }
        };
        for (int g = 0; g < k / 4; g++) group(g, nullptr);
        for (int i = 0; i < a.two; i++) group(a.list[i], a.second + size_t(i) * 128); // in any order
    }

    int inner = 0, parts = 0;
    std::vector<const Sheet*> x;
    std::vector<float> grow; // what the rows were divided by
    std::unique_ptr<Neural> engine;

private:
    void serve() {
        std::unique_lock<std::mutex> g(lock);
        for (;;) {
            change.wait(g, [&] { return over || !queue.empty(); });
            if (over) return;
            const auto f = std::move(queue.front());
            queue.pop_front();
            g.unlock();
            const char* const e = f(*engine);
            g.lock();
            if (e && !wrong) wrong = e;
            done++;
            change.notify_all();
        }
    }

    std::map<std::tuple<int, int, int, int>, Sheet> sheets;
    std::mutex lock, memory;
    std::condition_variable change;
    std::deque<std::function<const char*(Neural&)>> queue;
    int64_t asked = 0, done = 0;
    const char* wrong = nullptr;
    bool over = false;
    std::thread thread;
};
} // namespace zd
