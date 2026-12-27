"""timers.py TREE: puts timers into a copy of the engine (Qwen4, long passes). Never for the real tree."""
import sys
p = sys.argv[1] + '/src/hybrid.hpp'
assert '/prof/' in p
s = open(p).read()
def edit(pairs):
    global s
    for a, b in pairs:
        assert s.count(a) == 1, (s.count(a), a)
        s = s.replace(a, b)
edit([('''struct Hybrid : Branched {
''', '''struct Laps {
    std::map<std::string, std::pair<double, int>> t;
    double last = 0;
    static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
    void lap(const char* n) {
        const double u = now();
        if (n) t[n].first += u - last, t[n].second++;
        last = u;
    }
    ~Laps() {
        double all = 0;
        for (auto& [n, v] : t) all += v.first;
        std::vector<std::pair<double, std::string>> o;
        for (auto& [n, v] : t) o.push_back({v.first, n});
        std::sort(o.rbegin(), o.rend());
        for (auto& [v, n] : o) std::fprintf(stderr, "LAP %-14s %7.3f s %5.1f %%\\n", n.c_str(), v, 100 * v / all);
        std::fprintf(stderr, "LAP all %.3f s\\n", all);
    }
};
static Laps laps;

struct Hybrid : Branched {
'''),
('''            return first(r);
        });
        multiply(down, a, wa);
''', '''            return first(r);
        });
        laps.lap("norm of gates");
        multiply(down, a, wa);
        laps.lap("P down");
'''),
('''        multiply(up, a, wa);
    }''', '''        laps.lap("mid of gates");
        multiply(up, a, wa);
        laps.lap("P up");
    }'''),
('''            return y + size_t(r) * size_t(D);
        });
        copied = false;
    }''', '''            return y + size_t(r) * size_t(D);
        });
        copied = false;
        laps.lap("mix of gates");
    }'''),
('''        if (f.m[0].t.panels) lexical(f);
        foresee(l);
''', '''        laps.lap(nullptr);
        if (f.m[0].t.panels) lexical(f);
        laps.lap("lexical");
        foresee(l);
        laps.lap("foresee");
'''),
('''        multiply(f.m[3], a, wa);
        if (f.looks)
            remember(l);
        else
            recurrence(l);
''', '''        multiply(f.m[3], a, wa);
        laps.lap("P mixer in");
        if (f.looks)
            remember(l);
        else
            recurrence(l);
        laps.lap(f.looks ? "remember" : "recurrence");
'''),
('''        if (f.looks) attend(l);
''', '''        if (f.looks) attend(l);
        laps.lap("attend");
'''),
('''        multiply(f.m[4], y, size_t(D));
        join();
''', '''        laps.lap("codes of m4");
        multiply(f.m[4], y, size_t(D));
        laps.lap("P mixer out");
        join();
        laps.lap("join");
'''),
('''        notice(l);
''', '''        notice(l);
        laps.lap("notice");
'''),
('''        multiply(f.m[7], b, wb);
''', '''        multiply(f.m[7], b, wb);
        laps.lap("P router");
'''),
('''        x = y;
''', '''        x = y;
        laps.lap("choose");
'''),
('''        m.store->sure(!broken);
        join();
''', '''        laps.lap("experts");
        m.store->sure(!broken);
        join();
        laps.lap("join");
''')])
s = s.replace('#include "', '#include <chrono>\n#include <map>\n#include <string>\n#include "', 1)
open(p, 'w').write(s)
