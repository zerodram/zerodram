"""laps4.py TREE: where the recurrence spends its time (thread seconds), and which weights the attention has. After laps2 and laps3."""
import sys
t = sys.argv[1]; assert '/prof/' in t
p = t + '/src/hybrid.hpp'; s = open(p).read()
def ch(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:100])
    s = s.replace(a, b)
ch('''struct Hybrid : Branched {
''', '''struct Ticks5 {
    std::atomic<int64_t> t[12]{};
    const char* name[12] = {"flows: keep", "flows: convolution+norm", "fold", "near keys", "turn", "wider", "state", "decay", "near values", "gated", "", ""};
    ~Ticks5() { for (int i = 0; i < 10; i++) std::fprintf(stderr, "LAP recurrence, threads: %-24s %8.3f s\\n", name[i], double(t[i]) / 1e9); }
};
static Ticks5 ticks5;
struct Kinds5 {
    std::atomic<int64_t> n[8]{};
    ~Kinds5() { double a = 0; for (auto& i : n) a += double(i); std::fprintf(stderr, "LAP groups: all 0: %.3f, <16: %.3f, <128: %.3f, <256: %.3f, <4096: %.3f, more: %.3f\\n", double(n[0]) / a, double(n[1]) / a, double(n[2]) / a, double(n[3]) / a, double(n[4]) / a, double(n[5]) / a); }
};
static Kinds5 kinds5;

struct Hybrid : Branched {
''')
ch('''        for (size_t i = 1; i < q.state.size(); i++)
            for (int j = 0; j < KEEP; j++) keep(q.state[i].at - KEEP + j, past.last(p, q.state[i].p(), j));
''', '''        int64_t t0 = Ticks::now();
        const auto lap = [&](int i) { const int64_t t1 = Ticks::now(); ticks5.t[i] += t1 - t0; t0 = t1; };
        for (size_t i = 1; i < q.state.size(); i++)
            for (int j = 0; j < KEEP; j++) keep(q.state[i].at - KEEP + j, past.last(p, q.state[i].p(), j));
''')
ch('''        for (int t = end - 1; t >= at; t--) { // the inputs of earlier tokens are still there
''', '''        lap(0);
        struct End { decltype(lap)& l; ~End() { l(1); } } end5{lap};
        for (int t = end - 1; t >= at; t--) { // the inputs of earlier tokens are still there
''')
ch('''            const int pos = line[size_t(r)].pos;
            if (pos == q.state[now].at + R) {
''', '''            const int pos = line[size_t(r)].pos;
            int64_t t0 = Ticks::now();
            const auto lap = [&](int i) { const int64_t t1 = Ticks::now(); ticks5.t[i] += t1 - t0; t0 = t1; };
            if (pos == q.state[now].at + R) {
''')
ch('''            const int from = pos % R, count = std::min(R - from, q.first + q.count - r);
''', '''            lap(2);
            const int from = pos % R, count = std::min(R - from, q.first + q.count - r);
''')
ch('''            const bool old = q.state[now].at;
''', '''            lap(3);
            const bool old = q.state[now].at;
''')
ch('''            for (int h = j * twins; h < (j + 1) * twins; h++) {
                if (old) {
                    wider(Flow::matrix(p, q.state[now].p(), h), UNIT * UNIT, o.state);
                    (m.isa->state && count > 3 ? m.isa->state : state4)(o.state, o.turned, 2 * count, o.found);
                }
''', '''            lap(4);
            for (int h = j * twins; h < (j + 1) * twins; h++) {
                if (old) {
                    wider(Flow::matrix(p, q.state[now].p(), h), UNIT * UNIT, o.state);
                    lap(5);
                    (m.isa->state && count > 3 ? m.isa->state : state4)(o.state, o.turned, 2 * count, o.found);
                    lap(6);
                }
''')
ch('''                    const float *had = o.found + 2 * i * UNIT, *gave = had + UNIT;''', '''                    lap(7);
                    const float *had = o.found + 2 * i * UNIT, *gave = had + UNIT;''')
ch('''                    gated(out, in + wide + h * UNIT, f, h * UNIT, UNIT, inverse(out, UNIT, 1.f / float(UNIT)),
                          second(r + i) + h * UNIT);
''', '''                    lap(8);
                    gated(out, in + wide + h * UNIT, f, h * UNIT, UNIT, inverse(out, UNIT, 1.f / float(UNIT)),
                          second(r + i) + h * UNIT);
                    lap(9);
''')
ch('''                const int32_t* w = &o.w[i * GROUP];
''', '''                const int32_t* w = &o.w[i * GROUP];
                { const int32_t top4 = std::max(std::max(w[0], w[1]), std::max(w[2], w[3])); static thread_local int skip; if (++skip % 16 == 0) kinds5.n[!top4 ? 0 : top4 < 16 ? 1 : top4 < 128 ? 2 : top4 < 256 ? 3 : top4 < 4096 ? 4 : 5]++; }
''')
open(p, 'w').write(s)
