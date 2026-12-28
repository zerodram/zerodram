"""passes.py FILE...: reads and waits of the passes after a long reading"""
import re, sys
for name in sys.argv[1:]:
    rows = []
    for l in open(name):
        m = re.match(r'([\d.]+) PASS rows (\d+) took (\d+) ms uses (\d+) reads (\d+) waits (\d+) all ([\d.]+) used ([\d.]+)', l)
        if m: rows.append([float(m[1])] + [int(x) for x in m.groups()[1:6]] + [float(m[7]), float(m[8])])
    end = [i for i, r in enumerate(rows) if r[1] > 64][-1]; out = []
    for a, b in ((0, 5), (5, 10), (10, 20), (20, 40), (40, 80), (80, 200)):
        v = rows[end + 1 + a:end + 1 + b]
        if len(v) > 2: out.append('%d-%d: %.0f ms %.0f/%.0f' % (a, b, sum(r[2] for r in v) / len(v), sum(r[4] for r in v) / len(v), sum(r[5] for r in v) / len(v)))
    print(name.split('/')[-1].replace('.err', '').ljust(16), '| '.join(out), '| first 40: %.2f s' % (sum(r[2] for r in rows[end + 1:end + 41]) / 1e3))
