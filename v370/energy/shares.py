import re, sys
rows = []; on = False
for l in open(sys.argv[1]):
    if 'Sort by top of stack' in l: on = True
    m = re.match(r'\s+(.*?)\s+\(in (.*?)\)\s+(\d+)', l) if on else None
    if m: rows.append((int(m.group(3)), m.group(1)))
skip = ('__psynch_cvwait', '__ulock_wait', '__workq_kernreturn', 'read', '__select', '__semwait_signal'); busy = [r for r in rows if r[1] not in skip]; t = sum(r[0] for r in busy); u = sum(n for n, f in rows if f == '__ulock_wait'); g = {}
for n, f in busy:
    k = 'PRODUCTS' if 'both<' in f or 'grid_dot' in f or 'one<' in f else 'POOL' if 'Pool::' in f else 'rest'
    g[k] = g.get(k, 0) + n
print(' '.join('%s %.1f %%' % (k, 100 * n / (t + u)) for k, n in sorted(g.items(), key=lambda x: -x[1])), 'asleep %.1f %%' % (100 * u / (t + u)))
