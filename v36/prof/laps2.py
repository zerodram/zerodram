"""laps2.py TREE: timers for the sweep. Only for copies."""
import sys
t = sys.argv[1]; assert '/prof/' in t
class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120])
        s.t = s.t.replace(a, b)
    def w(s): open(s.p, 'w').write(s.t)
f = F(t + '/src/decoder.hpp')
f.ch('''// One pass over the layers for the rows in `line`.''', '''struct Laps {
    std::map<std::string, std::pair<double, long>> t;
    std::mutex lock;
    static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
    void add(const std::string& n, double v) { std::lock_guard<std::mutex> g(lock); t[n].first += v; t[n].second++; }
    ~Laps() { for (auto& [n, v] : t) std::fprintf(stderr, "LAP %-34s %8.3f s %8ld times\\n", n.c_str(), v.first, v.second); }
};
static Laps laps;

// One pass over the layers for the rows in `line`.''')
f.ch('            wait(due[SHARDS - 1], i - FLEET + 1);\n            const uint8_t* const p = broken ? nullptr : ask(j.expert, t.at);\n',
 '''            double t0 = Laps::now();
            const auto lap = [&](const char* name) { const double t1 = Laps::now(); laps.add(name, t1 - t0); t0 = t1; };
            wait(due[SHARDS - 1], i - FLEET + 1);
            lap("experts, threads: wait for memory");
            const uint8_t* const p = broken ? nullptr : ask(j.expert, t.at);
            lap("experts, threads: wait for disk");
''')
f.ch('''                for (int k = 0; k < t.count; k++) {
                    std::memcpy(B::row(in, k)''', '''                lap("experts, threads: unpack");
                for (int k = 0; k < t.count; k++) {
                    std::memcpy(B::row(in, k)''')
f.ch('''            wait(turn, i);
''', '''            lap("experts, threads: gather");
            wait(turn, i);
            lap("experts, threads: wait for engine");
''')
f.ch('''            pass(turn);
''', '''            pass(turn);
            lap(high <= 64 ? "experts, engine 64" : high <= 128 ? "experts, engine 128" : high <= 256 ? "experts, engine 256" : high <= 512 ? "experts, engine 512" : high <= 1024 ? "experts, engine 1024" : "experts, engine 2048");
''')
f.ch('''                pass(due[s]);
            }
''', '''                pass(due[s]);
            }
            lap("experts, threads: add");
''')
f.w()
f = F(t + '/src/sweep.hpp')
f.ch('''            w.job = step[w.at].run(now);
''', '''            const double t0 = Laps::now();
            w.job = step[w.at].run(now);
            laps.add("chain step " + std::to_string(w.at + (step.size() == 10 && w.at ? 0 : step.size() == 10 ? 100 : 1)), Laps::now() - t0);
''')
f.ch('''                net.finish(soon);
''', '''                const double t0 = Laps::now();
                net.finish(soon);
                laps.add("chain: wait for engine", Laps::now() - t0);
''')
f.ch('''            layer(l, l + 1 == L);
            if (l + 1 < L) experts(l);
''', '''            double t0 = Laps::now();
            layer(l, l + 1 == L);
            double t1 = Laps::now(); laps.add(m.hybrid[size_t(l)].looks ? "1 layer, attention" : "1 layer, recurrence", t1 - t0);
            if (l + 1 < L) experts(l), laps.add("1 experts", Laps::now() - t1);
''')
f.ch('''        chain(step);
    }
''', '''        laps.add("chain: weights", Laps::now() - begin4);
        chain(step);
    }
''')
f.ch('''        HybridLayer& f = m.hybrid[size_t(l)];
        std::vector<Step> step;
''', '''        const double begin4 = Laps::now();
        HybridLayer& f = m.hybrid[size_t(l)];
        std::vector<Step> step;
''')
f.w()
f = F(t + '/src/bridge.hpp')
f.ch('''            const char* const e = f(*engine);
''', '''            const auto t0 = std::chrono::steady_clock::now();
            const char* const e = f(*engine);
            busy4 += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
''')
f.ch('''    bool over = false;
''', '''    bool over = false;
    double busy4 = 0;
''')
f.ch('''        change.notify_all();
        thread.join();
''', '''        change.notify_all();
        thread.join();
        std::fprintf(stderr, "LAP engine, products of the chains %.3f s\\n", busy4);
''')
f.w()
