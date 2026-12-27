import sys
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path.insert(0, S + '/t')
from edit import F
f = F(S + '/t/pre/tree/src/decoder.hpp')
f.ch('''                            tree_dot(e.t[0], p, c, in, a.acc);
''', '''                            { const uint64_t t0 = ticks(); tree_dot(e.t[0], p, c, in, a.acc); const uint64_t t1 = ticks(); if (zd_twice) { tree_dot(e.t[0], p, c, in, a.acc); const uint64_t t2 = ticks(); zd_time[id][0] += t1 - t0; zd_time[id][1] += t2 - t1; zd_time[id][2]++; } }
''')
f.ch('''                        tree_dot(e.t[1], p, c, y.row, a.acc);
''', '''                        { const uint64_t t0 = ticks(); tree_dot(e.t[1], p, c, y.row, a.acc); const uint64_t t1 = ticks(); if (zd_twice) { tree_dot(e.t[1], p, c, y.row, a.acc); const uint64_t t2 = ticks(); zd_time[id][3] += t1 - t0; zd_time[id][4] += t2 - t1; zd_time[id][5]++; } }
''')
f.w()
f = F(S + '/t/pre/tree/src/kernels.hpp')
f.ch('''constexpr int FEW = 8;''', '''extern int zd_twice; extern uint64_t zd_time[64][8];
constexpr int FEW = 8;''')
f.w()
s = open(S + '/t/pre/ahead.cpp').read()
s = s.replace('extern int zd_far;', 'extern int zd_far; namespace zd { int zd_twice = 0; uint64_t zd_time[64][8]; }')
s = s.replace('    std::vector<std::vector<double>> ms(far.size());', '    if (getenv("TWICE")) { zd::zd_twice = 1; const double a = now(); int n = 0; while (now() - a < 8) pass(), n++; zd::zd_twice = 0; for (int i = 0; i < 8; i++) { const uint64_t* q = zd::zd_time[i]; printf("thread %d: gates %.0f ns a panel, again %.0f, %.0f a pass; down %.0f ns, again %.0f, %.0f a pass; in all %.2f ms, again %.2f\\n", i, double(q[0]) / double(q[2]), double(q[1]) / double(q[2]), double(q[2]) / n, double(q[3]) / double(q[5]), double(q[4]) / double(q[5]), double(q[5]) / n, double(q[0] + q[3]) / n / 1e6, double(q[1] + q[4]) / n / 1e6); } printf("%.1f ms a pass\\n", (now() - a) * 1e3 / n); return 0; }\n    std::vector<std::vector<double>> ms(far.size());')
open(S + '/t/pre/twice.cpp', 'w').write(s)
