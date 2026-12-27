import os, sys
class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120]); s.t = s.t.replace(a, b); return s
    def cut(s, a, b, new):
        i = s.t.index(a); j = s.t.index(b, i); s.t = s.t[:i] + new + s.t[j:]
    def save(s): open(s.p, 'w').write(s.t)
f = F('src/bridge.hpp')
f.ch('''    enum Role { INPUTS, WEIGHTS, RESULTS, ROWS, FIRST, SHIFT, SECOND, SHIFT2, SUMS };
''', '''    enum Role { INPUTS, WEIGHTS, RESULTS, ROWS, FIRST, BACK, SCALE, SHIFT, MEAN, SECOND, SUMS };
''')
f.ch('''#include <condition_variable>
''', '''#include <cmath>
#include <condition_variable>
''')
f.ch('''        parts = (k + INNER - 1) / INNER;
''', '''        parts = (k + INNER - 1) / INNER;
        grow.resize(size_t(n));
''')
f.ch('''    void put(int r, const float* v) {
''', '''    // Half precision ends at 65504, and some rows have larger numbers. So every one is multiplied with a power of two that makes
    // its largest number 4 to 8, and what comes out is divided by it.
    void put(int r, const float* v) {
        float32x4_t m = vdupq_n_f32(0);
        for (int d = 0; d < inner; d += 4) m = vmaxnmq_f32(m, vabsq_f32(vld1q_f32(v + d)));
        int e = 3;
        if (const float most = vmaxnmvq_f32(m); most > 0) std::frexp(most, &e);
        const float by = std::ldexp(1.f, 3 - e);
        grow[size_t(r)] = std::ldexp(1.f, e - 3);
''')
f.ch('''vst1q_f16(o + d, vcombine_f16(vcvt_f16_f32(vld1q_f32(from + d)), vcvt_f16_f32(vld1q_f32(from + d + 4))));''',
 '''vst1q_f16(o + d, vcombine_f16(vcvt_f16_f32(vmulq_n_f32(vld1q_f32(from + d), by)), vcvt_f16_f32(vmulq_n_f32(vld1q_f32(from + d + 4), by))));''')
f.cut("    // The unfolded panel of a, times", "    int inner = 0, parts = 0;", '''    static constexpr float DIGITS = 4096; // weights are divided by it

    // The unfolded panel of a. to(input, o): where its 32 numbers go, two times 16.
    template <class To> static void spread(const Arena& a, int k, To&& to) {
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
                    vst1q_f16(o[j][h], vcvtq_n_f16_s16(lo, 12));
                    vst1q_f16(o[j][h] + 8, vcvtq_n_f16_s16(hi, 12));
                }
            }
        };
        for (int g = 0; g < k / 4; g++) group(g, nullptr);
        for (int i = 0; i < a.two; i++) group(a.list[i], a.second + size_t(i) * 128); // in any order
    }

''')
f.ch('''    std::vector<const Sheet*> x;
''', '''    std::vector<const Sheet*> x;
    std::vector<float> grow; // what the rows were divided by
''')
f.save()
f = F('src/decoder.hpp')
f.ch('''                        const Columns& c = of[size_t(p)];
                        for (int d = 0; d < R; d += 4) {
                            const F e = vcvt_f32_f16(vld1_f16(v + d));
                            vst1q_f32(to + d, o.part ? vaddq_f32(vld1q_f32(to + d), e) : vfmaq_n_f32(e, vcvt_f32_f16(vld1_f16(c.bias + d)), c.base));
                        }
''', '''                        const Columns& c = of[size_t(p)];
                        const float by = net->grow[size_t(from + r)] * c.unit * B::DIGITS;
                        for (int d = 0; d < R; d += 4) {
                            const F s = vmulq_n_f32(vcvt_f32_f16(vld1_f16(c.scale + d)), by),
                                    old = o.part ? vld1q_f32(to + d) : vmulq_n_f32(vcvt_f32_f16(vld1_f16(c.bias + d)), c.base);
                            vst1q_f32(to + d, vfmaq_f32(old, vcvt_f32_f16(vld1_f16(v + d)), s));
                        }
''')
f.ch('''B::spread(a, K, of[size_t(p)], [&]''', '''B::spread(a, K, [&]''')
f.cut('''    // The experts on the neural engine. Every''', '''    // Up to CHUNKS rows of an expert.
    struct Chore {''', '''    // The experts on the neural engine. Every thread prepares one, waits until it is its turn, and adds the results in the order
    // of the experts.
    void fleet() {
        using B = Bridge;
        constexpr int MOST = 2048, SLOTS = 6;
        struct Task {
            int job, at, count;
        };
        std::vector<Task> task;
        for (int i = 0; i < int(job.size()); i++)
            for (int k = 0; k < job[size_t(i)].count; k += MOST) task.push_back({i, k, std::min(MOST, job[size_t(i)].count - k)});
        // The gates need their true size: the factors of the rows, divided by this power of two, and those of the columns, times it.
        const float middle = *std::max_element(net->grow.begin(), net->grow.end()) / 16;
        std::mutex door;
        std::condition_variable next;
        int turn = 0, due = 0;
        const char* wrong = nullptr;
        const auto pass = [&](int& v) {
            {
                std::lock_guard<std::mutex> g(door);
                v++;
            }
            next.notify_all();
        };
        const auto wait = [&](const int& v, int i) {
            std::unique_lock<std::mutex> g(door);
            next.wait(g, [&] { return v >= i; });
        };
        z.pool.run(int(task.size()), [&](int i, int id) {
            Arena& a = z.arena[size_t(id)];
            const Task& t = task[size_t(i)];
            const Job& j = job[size_t(t.job)];
            const User* const u = &user[size_t(j.first + t.at)];
            const int slot = i % SLOTS, high = B::height(t.count);
            wait(due, i - SLOTS + 1);
            const uint8_t* const p = broken ? nullptr : ask(j.expert, t.at);
            const B::Sheet &in = net->sheet(B::ROWS, slot, high, D), &first = net->sheet(B::FIRST, slot, D, 2 * M), &back = net->sheet(B::BACK, slot, high, 1),
                           &size = net->sheet(B::SCALE, slot, 1, 2 * M), &shift = net->sheet(B::SHIFT, slot, 1, 2 * M), &mean = net->sheet(B::MEAN, slot, 1, M),
                           &second = net->sheet(B::SECOND, slot, M, D), &sums = net->sheet(B::SUMS, slot, high, D);
            float *const by = a.row, *const plus = by + D; // of the columns of the result
            if (p) {
                const Expert e = expert(p);
                for (int q = 0; q < e.t[0].panels; q++) { // every panel has the gates of 16 hidden units, and what they multiply
                    a.unfold(e.t[0], q);
                    B::spread(a, D, [&](int k, float16_t** to) {
                        to[0] = B::row(first, k) + 16 * q;
                        to[1] = to[0] + M;
                    });
                    const Columns o = e.columns(0, q, nullptr);
                    for (int d = 0; d < R; d++) {
                        const int c = 16 * q + d % 16 + d / 16 * M;
                        B::row(size, 0)[c] = float16_t(float(o.scale[d]) * o.unit * B::DIGITS * middle);
                        B::row(shift, 0)[c] = float16_t(float(o.bias[d]) * o.base);
                    }
                }
                for (int q = 0; q < e.t[1].panels; q++) {
                    a.unfold(e.t[1], q);
                    B::spread(a, M, [&](int k, float16_t** to) {
                        to[0] = B::row(second, k) + R * q;
                        to[1] = to[0] + 16;
                    });
                    const Columns o = e.columns(1, q, nullptr);
                    for (int d = 0; d < R; d++) by[R * q + d] = float(o.scale[d]) * o.unit * B::DIGITS, plus[R * q + d] = float(o.bias[d]) * o.base;
                }
                for (int k = 0; k < M; k++) B::row(mean, 0)[k] = float16_t(e.mean[k]);
                for (int k = 0; k < t.count; k++) {
                    std::memcpy(B::row(in, k), B::row(*net->x[size_t(u[k].row / B::BLOCK)], u[k].row % B::BLOCK), size_t(D) * 2);
                    *B::row(back, k) = float16_t(std::max(net->grow[size_t(u[k].row)] / middle, 0x1p-14f));
                }
                m.store->drop(j.expert, t.at + t.count < j.count);
            }
            wait(turn, i);
            const char* const bad = p ? net->engine->expert(in, first, back, size, shift, mean, second, sums) : nullptr;
            if (bad) {
                std::lock_guard<std::mutex> g(door);
                wrong = bad;
            }
            pass(turn);
            wait(due, i);
            if (p && !bad)
                for (int k = 0; k < t.count; k++) {
                    const float16_t* const from = B::row(sums, k);
                    float* const o = x + size_t(u[k].row) * size_t(D);
                    for (int d = 0; d < D; d += 4)
                        vst1q_f32(o + d, vfmaq_n_f32(vld1q_f32(o + d), vfmaq_f32(vld1q_f32(plus + d), vcvt_f32_f16(vld1_f16(from + d)), vld1q_f32(by + d)), u[k].share));
                }
            pass(due);
        });
        if (wrong) fail(wrong);
    }

''')
f.save()
f = F('src/neural.hpp')
i = f.t.index('    // [g, u] = x w'); j = f.t.index('\n', f.t.index('virtual const char* expert')) + 1
f.t = f.t[:i] + '''    // t = x w r s + b, [g, u] = t, h = silu(g) u - m, y = h v. r has one column, s, b and m have one row.
    virtual const char* expert(const Sheet& x, const Sheet& w, const Sheet& r, const Sheet& s, const Sheet& b, const Sheet& m, const Sheet& v,
                               const Sheet& y) = 0;
''' + f.t[j:]
f.save()
f = F('src/neural.mm')
f.cut('    const char* expert(const Sheet& x', '\nprivate:', '''    const char* expert(const Sheet& x, const Sheet& w, const Sheet& r, const Sheet& s, const Sheet& b, const Sheet& m, const Sheet& v,
                       const Sheet& y) override {
        return run({1, x.rows, x.columns, w.columns}, {{"x", &x}, {"w", &w}, {"r", &r}, {"s", &s}, {"b", &b}, {"m", &m}, {"v", &v}}, y);
    }
''')
f.cut('            const std::string t = p.call("add"', '        }\n        std::vector<std::pair<const char*, Shape>> shapes;', '''            const Shape both{rows, k[3]}, one{rows, units};
            const std::string size = p.ints({1, 1, rows, units}),
                              q = p.call("mul", {{"x", p.call("mul", {{"x", p.product("x", "w", both)}, {"y", "r"}}, both)}, {"y", "s"}}, both),
                              t = p.call("add", {{"x", q}, {"y", "b"}}, both),
                              gate = p.call("slice_by_size", {{"x", t}, {"begin", p.ints({0, 0, 0, 0})}, {"size", size}}, one),
                              up = p.call("slice_by_size", {{"x", t}, {"begin", p.ints({0, 0, 0, units})}, {"size", size}}, one),
                              // silu(g) = g/2 (1 + tanh(g/2)): the engine's own functions for it are three times less exact.
                              half = p.call("mul", {{"x", gate}, {"y", p.half(.5f)}}, one),
                              open = p.call("add", {{"x", p.call("tanh", {{"x", half}}, one)}, {"y", p.half(1)}}, one),
                              h = p.call("mul", {{"x", p.call("mul", {{"x", half}, {"y", open}}, one)}, {"y", up}}, one);
            p.product(p.call("sub", {{"x", h}, {"y", "m"}}, one), "v", {rows, y.columns}, "y");
''')
f.save()
