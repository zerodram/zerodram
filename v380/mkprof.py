"""mkprof.py: a copy of the tree in t/mega/prof with timers; prints to stderr what the passes of the model (not of its scout) take"""
import os, shutil, sys
S = os.environ['S']; sys.path.insert(0, S + '/t'); from edit import F
T = S + '/t/mega/prof'
shutil.rmtree(T); shutil.copytree(S + '/big/mega', T, ignore=shutil.ignore_patterns('.git'))
f = F(T + '/src/hybrid.hpp')
f.ch("    void go(const int32_t* cancel) override {\n", """    enum { CHOOSE, GATHER, HEADS, LEARN, RECUR, EXPERTS, ALL, KINDS };
    struct Prof { double t[KINDS] = {}; int64_t rows = 0, passes = 0, reads = 0; };
    static double tick() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
    Prof& prof(int rows) const { static Prof p[2], other; return m.guide ? other : p[rows >= 32]; }
    int counted = 0;
    static int& current() { static int c = 0; return c; }
    struct Lap { Hybrid& h; int k; double from = tick(); ~Lap() { h.prof(current()).t[k] += tick() - from; } };
    void go(const int32_t* cancel) override {
        const double begin = tick(); counted = int(line.size()); if (!m.guide) current() = counted;
        work(cancel);
        Prof& q = prof(counted); q.t[ALL] += tick() - begin; q.rows += counted; q.passes++;
        const auto& f = static_cast<const FlowShape&>(*m.shape);
        if (m.guide) return;
        static int64_t before = 0, times = 0, seen = 0; q.reads += f.attic->reads() - before; before = f.attic->reads();
        if (counted >= 32 ? counted >= 600 || q.passes % 8 == 0 : q.passes % 50 == 0) {
            const double p = double(q.passes), M = 1e3 / p; int64_t d[8] = {}; if (m.store) { d[0] = m.store->reads.load(); d[1] = m.store->moved.load(); }
            fprintf(stderr, "PROF %s: %.0f passes, %.2f rows, %.2f ms each: choose %.2f, gather %.2f, heads %.2f, recurrence %.2f, experts %.2f, first halves %.2f; %.0f parts read, attic %.0f MB; experts read %.1f (%.1f MB)\\n", counted >= 32 ? "many" : "few", p, double(q.rows) / p, M * q.t[ALL], M * q.t[CHOOSE], M * q.t[GATHER], M * q.t[HEADS], M * q.t[RECUR], M * q.t[EXPERTS], M * q.t[LEARN], double(q.reads) / 16384 / p, double(f.attic->bytes()) / 1e6, double(d[0] - times) / p, double(d[1] - seen) / p / 1e6);
            times = d[0]; seen = d[1];
            q = Prof();
        }
    }
    void work(const int32_t* cancel) {
""")
f.ch("        choose_groups(l);\n        int most = 8;", "        { const Lap t{*this, CHOOSE}; choose_groups(l); }\n        int most = 8;")
f.ch("            to = gather(p, from);\n            z.pool.run(", "            { const Lap t{*this, GATHER}; to = gather(p, from); }\n            const Lap t{*this, HEADS};\n            z.pool.run(")
f.ch("    void learn(int l) {\n", "    void learn(int l) {\n        const Lap t0{*this, LEARN};\n")
f.ch("    void recurrence(int l) {\n", "    void recurrence(int l) {\n        const Lap t0{*this, RECUR};\n")
f.ch("    void experts(int l) {\n", "    void experts(int l) {\n        const Lap t0{*this, EXPERTS};\n")
f.ch("            all.take(best);\n", """            all.take(best);
            static FILE* const trace = std::getenv("ZD_TRACE") ? fopen(std::getenv("ZD_TRACE"), "wb") : nullptr;
            if (trace && !m.guide && n < 32) {
                static std::mutex one;
                std::lock_guard<std::mutex> g(one);
                const int32_t head[4] = {l, r, pos, int32_t(best.size())};
                fwrite(head, 4, 4, trace);
                fwrite(best.data(), 4, best.size(), trace);
                fflush(trace);
            }
""")
if os.environ.get('THRESH'):  # the least chosen score of every row, and how many groups are above some parts of it
    f.ch("        z.pool.run(F4, [&](int j, int) {\n            thread_local std::vector<int> best;", '''        if (n >= 600 && !m.guide) {
            static FILE* const out = fopen("/private/tmp/claude-501/s/054643510231/scratchpad/t/mega/thresh.bin", "wb");
            std::vector<std::array<float, 8>> rec{size_t(F4)};
            z.pool.run(F4, [&](int j, int) {
                const Line& q = line[size_t(far[size_t(j)])]; const Flow& past = flow(q.s); const int all = (q.pos + 1) / GROUP;
                std::vector<float> v; float score[Leaf::KEYS]; const size_t at = size_t(j * fours * ASKS);
                for (int k = 0; k * Leaf::KEYS < all; k++) { past.leaf(p, k).scores(&queries[at * size_t(UNIT)], &weigh[at], false, score); v.insert(v.end(), score, score + std::min(Leaf::KEYS, all - k * Leaf::KEYS)); }
                std::sort(v.begin(), v.end(), std::greater<>()); const float t = v[size_t(reach - 1)];
                auto& o = rec[size_t(j)]; o[0] = float(l); o[1] = float(q.pos); o[2] = t; o[3] = v[0]; int i = 4;
                for (const float c : {.95f, .9f, .8f, .7f}) o[size_t(i++)] = float(std::count_if(v.begin(), v.end(), [&](float x) { return x >= c * t; }));
            });
            fwrite(rec.data(), 32, rec.size(), out); fflush(out);
        }
        z.pool.run(F4, [&](int j, int) {
            thread_local std::vector<int> best;''')
    f.s = '#include <array>\n' + f.s
if os.environ.get('DETAIL'):
    exec(open(S + '/t/mega/detail.py').read())
if os.environ.get('ZEROS'):  # how many of the chosen groups get a weight in any head
    f.ch("            std::fill(w + four, w + step, int16_t(0));\n", '''            std::fill(w + four, w + step, int16_t(0));
            if (n < 32 && !m.guide) for (size_t c = 0; c < groups; c++) { int64_t v; std::memcpy(&v, w + 4 * c, 8); if (v) marks[size_t(r) * 600 + c].store(1, std::memory_order_relaxed); if (v) marks[size_t(r) * 600 + c + size_t(32 + 32 * g) * 600].store(1, std::memory_order_relaxed); }
''')
    f.ch("    void attend(int l) {\n", '''    std::vector<std::atomic<uint8_t>> marks = std::vector<std::atomic<uint8_t>>(600 * 96);
    void attend(int l) {
        struct End { Hybrid& h; ~End() {
            if (h.n >= 32 || h.m.guide) return;
            static int64_t all = 0, some = 0, one = 0, calls = 0, pages = 0, keys = 0;
            for (int r = 0; r < h.n; r++) {
                size_t i = 0; int last = -1, lastk = -1;
                for (const Run& u : h.view[size_t(r)]) for (int t = u.first; t < u.first + u.count; t += 4, i++) {
                    const bool x = h.marks[size_t(r) * 600 + i].load(); all++; some += x; for (int g = 0; g < 2; g++) one += h.marks[size_t(r) * 600 + i + size_t(32 + 32 * g) * 600].load();
                    if (t / 32 != lastk) { lastk = t / 32; keys++; } if (x && t / 32 != last) { last = t / 32; pages++; }
                }
            }
            for (auto& k : h.marks) k.store(0, std::memory_order_relaxed);
            if (++calls % 500 == 0) { fprintf(stderr, "PROF weights: of %.0f groups a row %.1f%% count in some head, %.1f%% on average in the 8 heads that share values; pages of 32 tokens: %.0f with keys, %.0f of them with values that count\\n", double(all) / double(calls), 100. * double(some) / double(all), 50. * double(one) / double(all), double(keys) / double(calls), double(pages) / double(calls)); all = some = one = keys = pages = 0; calls = 0; }
        } } const end{*this};
''')
f.s = '#include <atomic>\n#include <chrono>\n#include <cstdio>\n#include <mutex>\n' + f.s
f.w()
