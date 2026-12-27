"""watch.py TREE: a copy of the engine that prints the state of some rows after every layer, for both ways."""
import sys
t = sys.argv[1]; assert '/prof/' in t
p = t + '/src/sweep.hpp'; s = open(p).read()
a = '            layer(l, l + 1 == L);\n            if (l + 1 < L) experts(l);\n'
assert s.count(a) == 1
s = s.replace(a, '''            layer(l, l + 1 == L);
            const auto show = [&](const char* what, const float* v, int count) {
                double sum = 0, most = 0; int bad = 0;
                for (int i = 0; i < count; i++) { if (!std::isfinite(v[i])) { bad++; continue; } sum += double(v[i]) * v[i]; most = std::max(most, std::abs(double(v[i]))); }
                std::fprintf(stderr, "WATCH %d %s rms %.5g most %.5g bad %d\\n", l, what, std::sqrt(sum / count), most, bad);
            };
            if (l < 3 || l + 1 == L) {
                show("size", size.data(), int(size.size())); show("after", after.data(), int(after.size()));
                show("middle", middle.data(), n); show("grow", grow.data(), n); show("unit", unit.data(), n); show("share", share.data(), int(share.size()));
                std::vector<float> h; for (int k = 0; k < 4; k++) for (int d = 0; d < D; d++) h.push_back(state(n / 2, k)[d] * size[size_t(n / 2 * 4 + k)]);
                for (int k = 0; k < 4; k++) std::fprintf(stderr, "WATCH %d branch %d %.5g %.5g %.5g\\n", l, k, h[size_t(k * D)], h[size_t(k * D + 1)], h[size_t(k * D + 2)]);
            }
            if (l + 1 < L) { experts(l); if (l < 3) show("sums", results(0), n * D); }
''')
open(p, 'w').write(s)
