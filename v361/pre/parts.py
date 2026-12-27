import sys, shutil
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path.insert(0, S + '/t')
from edit import F
shutil.copy(S + '/big/next/src/decoder.hpp', S + '/t/pre/tree/src/decoder.hpp')
f = F(S + '/t/pre/tree/src/decoder.hpp')
f.ch('''                Arena& a = z.arena[size_t(id)];
                // First both steps of all experts that are in memory, then one after the other.
''', '''                Arena& a = z.arena[size_t(id)];
                struct Lap { uint64_t* z; uint64_t t = ticks(), from = t; void on(int k) { const uint64_t n = ticks(); z[k] += n - t; t = n; } ~Lap() { z[7] += ticks() - from; } } lap{zd_time[id]};
                // First both steps of all experts that are in memory, then one after the other.
''')
f.ch('''                const bool good = at != &none;
                const int c = j.count;
                if (part < T1) {
''', '''                const bool good = at != &none;
                const int c = j.count;
                lap.on(0);
                if (part < T1) {
''')
f.ch('''                            tree_dot(e.t[0], p, c, in, a.acc);
                            neon_floats(a.acc, c, e.columns(0, p, nullptr), no, own, 1, 1, a.row, R, false);
                            for (int k = 0; k < c; k++)
                                gate(a.row + k * R, e.mean + p * 16, e.size ? e.size + p * 16 : nullptr,
                                     units + size_t(j.first + k) * size_t(M) + p * 16, unused);
''', '''                            tree_dot(e.t[0], p, c, in, a.acc);
                            lap.on(1);
                            neon_floats(a.acc, c, e.columns(0, p, nullptr), no, own, 1, 1, a.row, R, false);
                            lap.on(2);
                            for (int k = 0; k < c; k++)
                                gate(a.row + k * R, e.mean + p * 16, e.size ? e.size + p * 16 : nullptr,
                                     units + size_t(j.first + k) * size_t(M) + p * 16, unused);
                            lap.on(3);
''')
f.ch('''                        y.row[k] = halve(code + b, M, q.zero, code + b, rest + b, sum + b / 4);
                        y.scale[k] = q.scale;
                    }
''', '''                        y.row[k] = halve(code + b, M, q.zero, code + b, rest + b, sum + b / 4);
                        y.scale[k] = q.scale;
                    }
                    lap.on(4);
''')
f.ch('''                for (int v; (v = y.left.load(std::memory_order_acquire)) != -1;) y.left.wait(v, std::memory_order_acquire);
                if (good) {
''', '''                for (int v; (v = y.left.load(std::memory_order_acquire)) != -1;) y.left.wait(v, std::memory_order_acquire);
                lap.on(5);
                if (good) {
''')
f.ch('''                        tree_dot(e.t[1], p, c, y.row, a.acc);
                        neon_floats(a.acc, c, e.columns(1, p, nullptr), no, y.scale, 1, 1, a.row, R, false);
                        for (int k = 0; k < c; k++)
                            std::memcpy(out + size_t(u[k].row * K + u[k].slot) * size_t(D) + p * R, a.row + k * R, R * 4);
''', '''                        tree_dot(e.t[1], p, c, y.row, a.acc);
                        lap.on(1);
                        neon_floats(a.acc, c, e.columns(1, p, nullptr), no, y.scale, 1, 1, a.row, R, false);
                        lap.on(2);
                        for (int k = 0; k < c; k++)
                            std::memcpy(out + size_t(u[k].row * K + u[k].slot) * size_t(D) + p * R, a.row + k * R, R * 4);
                        lap.on(6);
''')
# wall time of the whole function
f.ch('''        constexpr int A1 = 8, A2 = 16; // panels of a task
        const int K = slots,''', '''        struct Wall { uint64_t t = ticks(); ~Wall() { zd_time[60][0] += ticks() - t; } } wall;
        constexpr int A1 = 8, A2 = 16; // panels of a task
        const int K = slots,''')
f.w()
s = open(S + '/t/pre/ahead.cpp').read()
s = s.replace('extern int zd_far;', 'extern int zd_far; namespace zd { int zd_twice = 0; uint64_t zd_time[64][8]; }')
s = s.replace('    std::vector<std::vector<double>> ms(far.size());', '''    { std::memset(zd::zd_time, 0, sizeof zd::zd_time); const double a = now(); int n = 0; while (now() - a < seconds) pass(), n++; const double all = (now() - a) * 1e3 / n; static const char* const N[] = {"start", "dot", "floats", "gate", "encode", "wait", "copy", "ALL"}; double sum[8] = {}; for (int i = 0; i < 8; i++) for (int k = 0; k < 8; k++) sum[k] += double(zd::zd_time[i][k]) / n / 1e6 / 8;
      printf("%.2f ms a pass, %.2f in the experts; ms per thread:", all, double(zd::zd_time[60][0]) / n / 1e6); for (int k = 0; k < 8; k++) printf(" %s %.2f", N[k], sum[k]); puts(""); printf("%.0f degrees\\n", zd::hottest()); return 0; }
    std::vector<std::vector<double>> ms(far.size());''')
s = s.replace('#include <cstdio>', '#include <cstdio>\n#include <cstring>')
open(S + '/t/pre/parts.cpp', 'w').write(s)
