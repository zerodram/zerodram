import sys, numpy as np
from math import erf
src = open('logs.py').read().split('# reads by reason')[0]
exec(src)
# error of the forecasts of a layer, learned as it goes: running mean of the square over all experts near the edge
sig = np.full((43, 3), .15); rows = []; guess = {}; tok = -1
table = np.fromfile('tr/table.f32', 'f4')[:43 * 256].reshape(43, 256)
warm = 40
for k, a, b, v, t in ev1:
    if k == 2 and a == 0: tok += 1; guess = {}
    if k == 1: guess[a, b] = v
    if k == 0:
        o = np.argsort(-v); real = set(o[:6].tolist())
        for i in range(3):
            if (a, i) not in guess: continue
            g = guess[a, i]; q = np.argsort(-g)[:12]
            edge = (g[q[5]] + g[q[6]]) / 2
            for r, e in enumerate(q): rows.append((tok, a, i, r, (g[e] - (g[q[6]] if r < 6 else g[q[5]])), sig[a, i], e in real, table[a, e]))
            err = np.sqrt(np.mean((g[o[:10]] - v[o[:10]]) ** 2)); sig[a, i] += .1 * (err - sig[a, i])
r = np.array([x for x in rows if x[0] >= warm], 'f8')
print('forecasts', len(r))
for i in range(3):
    x = r[r[:, 2] == i]; z = x[:, 4] / x[:, 5]; bins = [-9, -2, -1, -.5, 0, .25, .5, 1, 1.5, 2, 3, 99]
    print('distance', i, ' '.join('%g:%.2f(%d)' % (lo, x[(z >= lo) & (z < hi), 6].mean() if ((z >= lo) & (z < hi)).any() else 0, ((z >= lo) & (z < hi)).sum()) for lo, hi in zip(bins, bins[1:])))
# by how usual an expert is, for those at 0..1
for i in range(3):
    x = r[(r[:, 2] == i)]; z = x[:, 4] / x[:, 5]; m = (z >= 0) & (z < 1); u = x[m, 7]
    qs = np.quantile(u, [0, .25, .5, .75, 1]); print('distance', i, 'by share', ' '.join('%.3f:%.2f' % (lo, x[m, 6][(u >= lo) & (u <= hi)].mean()) for lo, hi in zip(qs, qs[1:])))
np.save('tr/calib.npy', r)
