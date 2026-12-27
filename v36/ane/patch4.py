import sys
class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120]); s.t = s.t.replace(a, b); return s
    def save(s): open(s.p, 'w').write(s.t)
f = F(sys.argv[1] + '/src/decoder.hpp')
f.ch('''                // What the gates multiply can have any size, and with it the hidden units: divided by a power of two they are near 1.
                int ups = 0;
                std::frexp(*std::max_element(by, by + M), &ups);
                const float less = std::ldexp(1.f, -ups);
''', '''                // The hidden units can have any size. Divided by a power of two their largest mean is 4 to 8.
                float most = 0;
                for (int k = 0; k < M; k++) most = std::max(most, std::abs(e.mean[k]));
                int ups = 0;
                std::frexp(most > 0 ? most / 8 : *std::max_element(by, by + M), &ups);
                const float less = std::ldexp(1.f, -ups);
''')
f.save()
