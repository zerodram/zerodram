"""laps5.py TREE: where the new attention spends its time (thread seconds). Only for copies, after laps2.py."""
import sys
t = sys.argv[1]; assert '/prof/' in t
p = t + '/src/hybrid.hpp'; s = open(p).read()
def ch(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:100])
    s = s.replace(a, b)
ch('struct Hybrid : Branched {\n', '''struct Ticks {
    std::atomic<int64_t> t[16]{};
    const char* name[16] = {"collect", "queries", "scores", "softmax", "sums", "gates", "index scores", "best", "see", "remember", "", "", "", "", "", ""};
    static int64_t now() { return int64_t(clock_gettime_nsec_np(CLOCK_UPTIME_RAW)); }
    ~Ticks() { for (int i = 0; i < 10; i++) std::fprintf(stderr, "LAP attention, threads: %-14s %8.3f s\\n", name[i], double(t[i]) / 1e9); }
};
static Ticks ticks4;

struct Hybrid : Branched {
''')
ch('''        thread_local Room o;
        const Flow& past = flow(line[size_t(r)].s);
''', '''        thread_local Room o;
        int64_t t0 = Ticks::now();
        const auto lap = [&](int i) { const int64_t t1 = Ticks::now(); ticks4.t[i] += t1 - t0; t0 = t1; };
        const Flow& past = flow(line[size_t(r)].s);
''')
ch('''        std::fill(o.scale.begin() + ptrdiff_t(count), o.scale.end(), 0.f);
''', '''        std::fill(o.scale.begin() + ptrdiff_t(count), o.scale.end(), 0.f);
        lap(0);
''')
ch('''        o.score.resize(size_t(many) * four);
''', '''        o.score.resize(size_t(many) * four);
        lap(1);
''')
ch('''        o.w.resize(size_t(many) * step);
''', '''        o.w.resize(size_t(many) * step);
        lap(2);
''')
ch('''        o.sums(o.value, int(groups), o.w.data(), step, many, hd, sum);
''', '''        lap(3);
        o.sums(o.value, int(groups), o.w.data(), step, many, hd, sum);
        lap(4);
''')
ch('''hd, by[j], second(r) + h4 * hd);
        }
''', '''hd, by[j], second(r) + h4 * hd);
        }
        lap(5);
''')
ch('''            score.resize(size_t(all + EIGHT));
''', '''            int64_t t0 = Ticks::now();
            const auto lap = [&](int i) { const int64_t t1 = Ticks::now(); ticks4.t[i] += t1 - t0; t0 = t1; };
            score.resize(size_t(all + EIGHT));
''')
ch('''            best.resize(size_t(reach));
''', '''            lap(6);
            best.resize(size_t(reach));
''')
ch('''            find(score.data(), all, reach, best.data());
''', '''            find(score.data(), all, reach, best.data());
            lap(7);
''')
ch('''            seen4[size_t(r)] = reach * GROUP + q.pos + 1 - tail;
''', '''            seen4[size_t(r)] = reach * GROUP + q.pos + 1 - tail;
            lap(8);
''')
open(p, 'w').write(s)
