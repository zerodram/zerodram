"""laps7.py TREE: timers for the chains of steps, in a copy of the tree."""
import sys
t = sys.argv[1]
def edit(p, pairs):
    s = open(t + '/src/' + p).read()
    for a, b in pairs:
        assert s.count(a) == 1, (p, s.count(a), a[:80]); s = s.replace(a, b)
    open(t + '/src/' + p, 'w').write(s)
edit('bridge.hpp', [
('''namespace zd {
#ifdef __aarch64__
class Bridge {''', '''#include <cstdio>
namespace zd {
struct Laps {
    double t[16][16] = {}, wait[16] = {}, busy = 0, other[8] = {};
    long c[16][16] = {};
    static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
    ~Laps() { show(); }
    void show() {
        for (int k = 0; k < 16; k++) {
            double all = wait[k];
            for (int i = 0; i < 16; i++) all += t[k][i];
            if (!all) continue;
            std::fprintf(stderr, "LAP chain of %d steps: %.2f s, waits %.2f |", k, all, wait[k]);
            for (int i = 0; i < k; i++) std::fprintf(stderr, " %d: %.2f", i + 1, t[k][i]);
            std::fprintf(stderr, "\\n");
        }
        std::fprintf(stderr, "LAP engine busy %.2f s; tables %.2f history %.2f other %.2f %.2f %.2f\\n", busy, other[0], other[1], other[2], other[3], other[4]);
        for (auto& a : t) for (double& x : a) x = 0;
        for (double& x : wait) x = 0;
        for (double& x : other) x = 0;
        busy = 0;
    }
    Laps() = default;
    Laps& operator=(const Laps&) = default;
};
inline Laps laps;
#ifdef __aarch64__
class Bridge {'''),
('''                finish(soon);
                continue;
''', '''                const double t0 = Laps::now();
                finish(soon);
                laps.wait[step.size()] += Laps::now() - t0;
                continue;
'''),
('''            w.job = step[w.at].run(now);
''', '''            const double t0 = Laps::now();
            w.job = step[w.at].run(now);
            laps.t[step.size()][w.at] += Laps::now() - t0;
'''),
('''            const char* const e = f(*engine);
''', '''            const double t0 = Laps::now();
            const char* const e = f(*engine);
            laps.busy += Laps::now() - t0;
''')])
edit('blocks.hpp', [('''        const int K = t.t.k, all = t.t.panels * R;
''', '''        const int K = t.t.k, all = t.t.panels * R;
        struct Clock { double t = Laps::now(); ~Clock() { laps.other[0] += Laps::now() - t; } } clock;
''')])
edit('whole.hpp', [('''        const int low = from / R, panels = (to + R - 1) / R - low;
''', '''        const int low = from / R, panels = (to + R - 1) / R - low;
        struct Clock { double t = Laps::now(); ~Clock() { laps.other[1] += Laps::now() - t; } } clock;
'''),
('''        const int runs = int(part.run.size()) - 1;
''', '''        const int runs = int(part.run.size()) - 1;
        struct Clock { double t = Laps::now(); ~Clock() { laps.other[2] += Laps::now() - t; } } clock;
'''),
('''        z.pool.run(runs * G, [&](int i, int id) {
''', '''        struct Clock2 { double t = Laps::now(); int k; ~Clock2() { laps.other[k] += Laps::now() - t; } };
        { Clock2 clock2; clock2.k = 3;
        z.pool.run(runs * G, [&](int i, int id) {
'''),
('''            attention(l, part.run[size_t(k)], part.run[size_t(k + 1)], i / runs, id);
        });
''', '''            attention(l, part.run[size_t(k)], part.run[size_t(k + 1)], i / runs, id);
        }); }
''')])
