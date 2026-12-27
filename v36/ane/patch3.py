import sys
class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120]); s.t = s.t.replace(a, b); return s
    def save(s): open(s.p, 'w').write(s.t)
f = F(sys.argv[1] + '/src/decoder.hpp')
f.ch('''                    const Columns o = e.columns(0, q, nullptr);
                    for (int d = 0; d < R; d++) {
                        const int c = 16 * q + d % 16 + d / 16 * M;
                        B::row(size, 0)[c] = float16_t(float(o.scale[d]) * o.unit * B::DIGITS * middle);
                        B::row(offset, 0)[c] = float16_t(float(o.bias[d]) * o.base);
                    }
                }
''', '''                    const Columns o = e.columns(0, q, nullptr);
                    for (int d = 0; d < 16; d++) {
                        const int c = 16 * q + d;
                        B::row(size, 0)[c] = float16_t(float(o.scale[d]) * o.unit * B::DIGITS * middle);
                        B::row(offset, 0)[c] = float16_t(float(o.bias[d]) * o.base);
                        by[c] = float(o.scale[16 + d]) * o.unit * B::DIGITS * middle, plus[c] = float(o.bias[16 + d]) * o.base;
                    }
                }
                // What the gates multiply can have any size, and with it the hidden units: divided by a power of two they are near 1.
                int ups = 0;
                std::frexp(*std::max_element(by, by + M), &ups);
                const float less = std::ldexp(1.f, -ups);
                for (int k = 0; k < M; k++) {
                    B::row(size, 0)[M + k] = float16_t(by[k] * less);
                    B::row(offset, 0)[M + k] = float16_t(plus[k] * less);
                    B::row(mean, 0)[k] = float16_t(e.mean[k] * less);
                }
''')
f.ch('''by[R * q + d] = float(o.scale[d]) * o.unit * B::DIGITS, plus''', '''by[R * q + d] = float(o.scale[d]) * o.unit * B::DIGITS / less, plus''')
f.ch('''                for (int k = 0; k < M; k++) B::row(mean, 0)[k] = float16_t(e.mean[k]);
''', '')
f.save()
