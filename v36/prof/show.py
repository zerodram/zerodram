import sys
rows = [l.split() for l in open(sys.argv[1]) if l.startswith('GANTT')]
layer = None; E = {}; C = {}
for r in rows:
    if r[1] == 'layer': layer = r[2]; E[layer] = []; C[layer] = []
    elif r[1] == 'engine': E[layer].append((float(r[2]), float(r[3])))
    else: C[layer].append((float(r[2]), float(r[3]), int(r[5]), int(r[7])))
for l in E:
    t0 = min(E[l][0][0], C[l][0][0]); end = max(E[l][-1][1], C[l][-1][1])
    e = sum(b - a for a, b in E[l]); c = sum(x[1] - x[0] for x in C[l])
    print('layer', l, 'time %.1f ms, engine %.1f, cpu %.1f' % (end - t0, e, c), 'jobs', len(E[l]))
    by = {}
    for x in C[l]: by.setdefault(x[3], []).append(x[1] - x[0])
    print('  cpu steps, ms:', {k: round(sum(v) / len(v), 2) for k, v in sorted(by.items())})
    # by time slots of 1 ms: engine/cpu
    n = 150
    def busy(L, a, b): return sum(max(0, min(b, y[1]) - max(a, y[0])) for y in L) / (b - a)
    print('  engine', ''.join('#' if busy(E[l], t0 + i, t0 + i + 1) > .5 else '.' for i in range(n)))
    print('  cpu   ', ''.join('#' if busy(C[l], t0 + i, t0 + i + 1) > .5 else '.' for i in range(n)))
    lab = []
    for i in range(n):
        s = [x for x in C[l] if x[0] <= t0 + i + .5 < x[1]]
        lab.append(str(s[0][3]) if s else ' ')
    print('  step  ', ''.join(lab))
    lab = []
    for i in range(n):
        s = [x for x in C[l] if x[0] <= t0 + i + .5 < x[1]]
        lab.append('%x' % s[0][2] if s else ' ')
    print('  block ', ''.join(lab))
    d = sorted(b - a for a, b in E[l]); print('  engine jobs, ms:', [round(b - a, 2) for a, b in E[l]][28:49])
