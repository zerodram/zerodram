"""exactly.py TREE: a copy of the engine whose long passes multiply in single precision, as a reference for both ways."""
import sys
t = sys.argv[1]; assert '/prof/' in t
class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120])
        s.t = s.t.replace(a, b)
    def w(s): open(s.p, 'w').write(s.t)
f = F(t + '/src/decoder.hpp')
f.ch('#include <utility>\n', '#include <utility>\n#include <Accelerate/Accelerate.h>\n')
f.ch('''    template <class Fn> void encode(int k, int stride, Fn&& make) {
''', '''    std::vector<float> exactly;
    // The weights of the unfolded panel, [k][32].
    static void plainly(const Arena& a, int k, float* o) {
        for (int g = 0; g < k / 4; g++)
            for (int c = 0; c < R; c++)
                for (int j = 0; j < 4; j++) o[size_t(4 * g + j) * R + size_t(c)] = float(a.panel[128 * g + 4 * c + j]);
        for (int i = 0; i < a.two; i++)
            for (int c = 0; c < R; c++)
                for (int j = 0; j < 4; j++) o[size_t(4 * a.list[i] + j) * R + size_t(c)] += 128.f * float(a.second[size_t(i) * 128 + size_t(4 * c + j)]);
    }
    template <class Fn> void encode(int k, int stride, Fn&& make) {
        if (!direct) {
            exactly.resize(size_t(n) * size_t(k));
            rows([&](int r, int c, Arena& a) {
                Range own[R];
                const float* v = make(r, c, a, own);
                for (int i = 0; i < c; i++) std::memcpy(&exactly[size_t(r + i) * size_t(k)], v + size_t(i) * size_t(stride), size_t(k) * 4);
            });
            return;
        }
''')
f.ch('''        if (direct)
            couple(more);
        else
            crowd();
''', '''        if (direct)
            couple(more);
        else
            precise();
''')
f.ch('''    // Up to CHUNKS rows of an expert.
    struct Chore {''', '''    void precise() {
        std::atomic<int> turn{0};
        z.pool.run(int(job.size()), [&](int i, int id) {
            Arena& a = z.arena[size_t(id)];
            const Job& j = job[size_t(i)];
            const User* const u = &user[size_t(j.first)];
            const uint8_t* const p = ask(j.expert, false);
            const size_t c = size_t(j.count), d = size_t(D), k = size_t(M);
            thread_local std::vector<float> w, v, in, both, h, o;
            w.resize(d * 2 * k); v.resize(k * d); in.resize(c * d); both.resize(c * 2 * k); h.resize(c * k); o.resize(c * d);
            std::vector<float> s1(2 * k), b1(2 * k), s2(d), b2(d), panel(d * R);
            const Expert e = expert(p);
            for (int q = 0; q < e.t[0].panels; q++) {
                a.unfold(e.t[0], q);
                plainly(a, D, panel.data());
                const Columns t = e.columns(0, q, nullptr);
                for (size_t x4 = 0; x4 < R; x4++) {
                    const size_t to = size_t(q) * 16 + x4 % 16 + (x4 / 16) * k;
                    s1[to] = float(t.scale[x4]) * t.unit; b1[to] = float(t.bias[x4]) * t.base;
                    for (size_t r = 0; r < d; r++) w[r * 2 * k + to] = panel[r * R + x4];
                }
            }
            for (int q = 0; q < e.t[1].panels; q++) {
                a.unfold(e.t[1], q);
                plainly(a, M, panel.data());
                const Columns t = e.columns(1, q, nullptr);
                for (size_t x4 = 0; x4 < R; x4++) {
                    const size_t to = size_t(q) * R + x4;
                    s2[to] = float(t.scale[x4]) * t.unit; b2[to] = float(t.bias[x4]) * t.base;
                    for (size_t r = 0; r < k; r++) v[r * d + to] = panel[r * R + x4];
                }
            }
            for (size_t r = 0; r < c; r++) std::memcpy(&in[r * d], &exactly[size_t(u[r].row) * d], d * 4);
            cblas_sgemm(CblasRowMajor, CblasNoTrans, CblasNoTrans, int(c), int(2 * k), int(d), 1, in.data(), int(d), w.data(), int(2 * k), 0, both.data(), int(2 * k));
            for (size_t r = 0; r < c; r++)
                for (size_t x4 = 0; x4 < k; x4++) {
                    const float g = both[r * 2 * k + x4] * s1[x4] + b1[x4], up = both[r * 2 * k + k + x4] * s1[k + x4] + b1[k + x4];
                    h[r * k + x4] = g / (1 + std::exp(-g)) * up - float(e.mean[x4]);
                }
            cblas_sgemm(CblasRowMajor, CblasNoTrans, CblasNoTrans, int(c), int(d), int(k), 1, h.data(), int(k), v.data(), int(d), 0, o.data(), int(d));
            m.store->drop(j.expert, false);
            for (int now; (now = turn.load()) != i;) turn.wait(now);
            for (size_t r = 0; r < c; r++)
                for (size_t x4 = 0; x4 < d; x4++) x[size_t(u[r].row) * d + x4] += (o[r * d + x4] * s2[x4] + b2[x4]) * u[r].share;
            turn.fetch_add(1);
            turn.notify_all();
        });
    }

    // Up to CHUNKS rows of an expert.
    struct Chore {''')
f.w()
f = F(t + '/src/hybrid.hpp')
f.ch('''    void multiply(Matrix& t, float* out, size_t stride) {
''', '''    void multiply(Matrix& t, float* out, size_t stride) {
        if (!direct) {
            const auto some = [&](int first4, int last4) {
                z.pool.run(last4 - first4, [&](int i, int id) {
                    Arena& s = z.arena[size_t(id)];
                    const int p = first4 + i, k = t.t.k;
                    thread_local std::vector<float> w, o;
                    w.resize(size_t(k) * R); o.resize(size_t(n) * R);
                    s.unfold(t.t, p);
                    plainly(s, k, w.data());
                    const Columns c = t.columns(p, nullptr);
                    cblas_sgemm(CblasRowMajor, CblasNoTrans, CblasNoTrans, n, R, k, 1, exactly.data(), k, w.data(), R, 0, o.data(), R);
                    for (int r = 0; r < n; r++)
                        for (int d = 0; d < R; d++)
                            out[size_t(r) * stride + size_t(p * R + d)] = o[size_t(r * R + d)] * float(c.scale[d]) * c.unit + float(c.bias[d]) * c.base;
                });
            };
            if (!m.feed) some(0, t.t.panels);
            else for (const zd::Part& p : t.part) {
                t.t.base = m.feed->take(p.piece);
                some(p.first, p.last);
                m.feed->drop(p.piece);
            }
            return;
        }
''')
f.ch('        foretold = m.store && m.ways.n && m.store->scarce();\n', '        foretold = direct && m.store && m.ways.n && m.store->scarce();\n')
f.w()
