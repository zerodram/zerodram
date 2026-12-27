"""gantt.py TREE: prints when the steps of a layer and the jobs of the engine run. Only for copies, after laps2.py."""
import sys
t = sys.argv[1]; assert '/prof/' in t
class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120])
        s.t = s.t.replace(a, b)
    def w(s): open(s.p, 'w').write(s.t)
f = F(t + '/src/bridge.hpp')
f.ch('''            const auto t0 = std::chrono::steady_clock::now();
''', '''            const auto t0 = std::chrono::steady_clock::now();
            struct Say { std::chrono::steady_clock::time_point t; bool on; ~Say() { if (on) std::fprintf(stderr, "GANTT engine %.3f %.3f\\n", std::chrono::duration<double, std::milli>(t.time_since_epoch()).count(), std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count()); } } say{t0, gantt4};
''')
f.ch('''struct Bridge {
''', '''static bool gantt4 = false;
struct Bridge {
''') if 'struct Bridge {\n' in f.t else f.ch('class Bridge {\n', 'static bool gantt4 = false;\nclass Bridge {\n')
f.w()
f = F(t + '/src/sweep.hpp')
f.ch('''            w.job = step[w.at].run(now);
''', '''            w.job = step[w.at].run(now);
            if (gantt4) std::fprintf(stderr, "GANTT cpu %.3f %.3f block %d step %zu\\n", t0 * 1e3, Laps::now() * 1e3, now, w.at + (step.size() == 10 ? 0 : 1));
''')
f.ch('''        chain(step);
    }
''', '''        gantt4 = l == 6 || l == 7;
        if (gantt4) std::fprintf(stderr, "GANTT layer %d\\n", l);
        chain(step);
        gantt4 = false;
    }
''')
f.w()
