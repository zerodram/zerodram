"""laps3.py TREE: where the attention spends its time (thread seconds). Only for copies, after laps2.py."""
import sys
t = sys.argv[1]; assert '/prof/' in t
p = t + '/src/hybrid.hpp'; s = open(p).read()
def ch(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:100])
    s = s.replace(a, b)
ch('struct Hybrid : Branched {\n', '''struct Ticks {
    std::atomic<int64_t> t[16]{}; std::atomic<int64_t> some{0}, all{0}, rest{0};
    const char* name[16] = {"collect", "queries", "scores", "softmax", "weights", "sums", "gates", "index scores", "nth", "sort+see", "", "", "", "", "", ""};
    static int64_t now() { return int64_t(clock_gettime_nsec_np(CLOCK_UPTIME_RAW)); }
    ~Ticks() { for (int i = 0; i < 10; i++) std::fprintf(stderr, "LAP attention, threads: %-14s %8.3f s\\n", name[i], double(t[i]) / 1e9);
        std::fprintf(stderr, "LAP groups with a weight %.3f of all, tokens with a rest %.5f\\n", double(some) / double(std::max<int64_t>(all, 1)), double(rest) / 4 / double(std::max<int64_t>(all, 1))); }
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
ch('''        o.w.resize(four);
        o.weight.clear();
''', '''        o.w.resize(four);
        lap(2);
        o.weight.clear();
''')
ch('''            by[j] = shares(v, o.scale.data(), count, most, 0, o.w.data());
''', '''            by[j] = shares(v, o.scale.data(), count, most, 0, o.w.data());
            lap(3);
''')
ch('''            part4[j + 1] = o.some.size();
''', '''            part4[j + 1] = o.some.size();
            lap(4);
''')
ch('''                    if (const int32_t more = QuadWeights::rest(w[t]))
''', '''                    if (const int32_t more = QuadWeights::rest(w[t]); more && ++ticks4.rest)
''')
ch('''        // The same numbers of all heads one after the other''', '''        ticks4.some += int64_t(o.some.size()); ticks4.all += int64_t(groups) * many;
        // The same numbers of all heads one after the other''')
ch('''        for (int j = 0; j < many; j++) {
            const int h4 = from + j;
''', '''        lap(5);
        for (int j = 0; j < many; j++) {
            const int h4 = from + j;
''')
ch('''hd, by[j], second(r) + h4 * hd);
        }
''', '''hd, by[j], second(r) + h4 * hd);
        }
        lap(6);
''')
ch('''            const Flow& past = flow(q.s);
            const float* t = turn(r);
''', '''            const Flow& past = flow(q.s);
            int64_t t0 = Ticks::now();
            const auto lap = [&](int i) { const int64_t t1 = Ticks::now(); ticks4.t[i] += t1 - t0; t0 = t1; };
            const float* t = turn(r);
''')
ch('''            best.resize(size_t(all));
''', '''            lap(7);
            best.resize(size_t(all));
''')
ch('''            std::sort(best.begin(), good);
''', '''            lap(8);
            std::sort(best.begin(), good);
''')
ch('''            seen4[size_t(r)] = reach * GROUP + q.pos + 1 - tail;
''', '''            seen4[size_t(r)] = reach * GROUP + q.pos + 1 - tail;
            lap(9);
''')
open(p, 'w').write(s)
