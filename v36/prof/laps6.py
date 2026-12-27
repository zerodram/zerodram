"""laps6.py TREE: times of the steps of all chains, of the engine's jobs by shape, and of a layer's parts."""
import sys
T = sys.argv[1]
class F:
    def __init__(s, p): s.p = T + '/src/' + p; s.t = open(s.p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:90]); s.t = s.t.replace(a, b)
    def w(s): open(s.p, 'w').write(s.t)
f = F('bridge.hpp')
f.ch('namespace zd {\nclass Bridge {', '''#include <chrono>
#include <string>
namespace zd {
struct Laps {
    std::map<std::string, std::pair<double, long>> t;
    std::mutex lock;
    static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
    void add(const std::string& n, double s) { std::lock_guard<std::mutex> g(lock); auto& v = t[n]; v.first += s; v.second++; }
    ~Laps() { for (auto& [n, v] : t) std::fprintf(stderr, "LAP %-40s %8.3f s %8ld times\\n", n.c_str(), v.first, v.second); }
};
inline Laps laps;
class Bridge {''')
f.ch('            w.job = step[w.at].run(now);\n', '''            { const double t0 = Laps::now(); const size_t which = w.at;
            w.job = step[w.at].run(now);
            laps.add(std::string(name) + " step " + std::to_string(which + 1), Laps::now() - t0); }
''')
f.ch('                finish(soon);\n                continue;\n', '''                { const double t0 = Laps::now(); finish(soon); laps.add(std::string(name) + " waits for the engine", Laps::now() - t0); }
                continue;
''')
f.ch('    const int32_t* cancel = nullptr;\n', '    const int32_t* cancel = nullptr;\n    const char* name = "layer";\n')
f.w()
f = F('fleet.hpp')
f.ch('void Decoder::fleet() { Fleet(*this).run(); }', '''void Decoder::fleet() {
    const double t0 = Laps::now();
    net->name = "experts";
    Fleet(*this).run();
    net->name = "layer";
    laps.add("all experts", Laps::now() - t0);
}''')
for a in ('return e.product(in, a, y, n);', 'return e.product(to, w, o, n);'):
    f.ch(a, 'const double t0 = Laps::now(); const char* const bad = ' + a[7:] + ' laps.add("engine, experts " + std::string(' + ('"1 "' if 'in, a' in a else '"2 "') + ') + std::to_string(n) + " x " + std::to_string(' + ('in' if 'in, a' in a else 'to') + '.rows / n), Laps::now() - t0); return bad;')
f.w()
f = F('sweep.hpp')
f.ch('return e.product(x, *w, y, parts); });', 'const double t0 = Laps::now(); const char* const bad = e.product(x, *w, y, parts); laps.add("engine, layer", Laps::now() - t0); return bad; });')
f.w()
f = F('fleet.hpp')
f.ch('        struct Taken { // their', '        const double t0 = Laps::now();\n        struct Taken { // their')
f.ch('        int bundles[TOGETHER + 1] = {}; // of rows\n', '        laps.add("experts load: wait for the disk", Laps::now() - t0);\n        const double t1 = Laps::now();\n        int bundles[TOGETHER + 1] = {}; // of rows\n')
f.ch('''        d.z.pool.run(all + bundles[g.count], [&](int t, int id) {
            Arena& w = d.z.arena[size_t(id)];
''', '''        struct Sum { double v[3][16][8]{}; ~Sum() { for (int k = 0; k < 3; k++) { double a = 0, b = 0; for (int i = 0; i < 16; i++) (i < 4 ? a : b) += v[k][i][0]; laps.add(k == 0 ? "experts load, threads: rows" : k == 1 ? "experts load, threads: unfold" : "experts load, threads: spread", a + b); } } } sum;
        struct Lap { double t = Laps::now(); double* to; explicit Lap(double* o) : to(o) {} void next(double* o) { const double u = Laps::now(); *to += u - t; t = u; to = o; } ~Lap() { *to += Laps::now() - t; } };
        d.z.pool.run(all + bundles[g.count], [&](int t, int id) {
            Arena& w = d.z.arena[size_t(id)];
            Lap lap(&sum.v[t >= all ? 0 : 1][id][0]);
''')
f.ch('            B::levels(w, inputs, level);\n', '            lap.next(&sum.v[2][id][0]);\n            B::levels(w, inputs, level);\n')
f.ch('        return net.start([&in, &a, &y', '        laps.add("experts load: work", Laps::now() - t1);\n        return net.start([&in, &a, &y')
f.w()
