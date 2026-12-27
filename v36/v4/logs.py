"""logs.py LOG [FIRST_TOKEN]: how good are the forecasts, and what does the disk do with them?"""
import sys, numpy as np
from collections import defaultdict
raw = open(sys.argv[1], 'rb').read(); at = 0; ev = []
while at + 24 <= len(raw):
    kind, a, b, n = np.frombuffer(raw, 'i4', 4, at); t = np.frombuffer(raw, 'f8', 1, at + 16)[0]; at += 24
    if at + 4 * n > len(raw): break
    v = np.frombuffer(raw, 'f4' if kind < 2 else 'i4', n, at) if n else None; at += 4 * n
    ev.append((int(kind), int(a), int(b), v, float(t)))
# passes: kind 2 with layer 0
starts = [i for i, e in enumerate(ev) if e[0] == 2 and e[1] == 0]
single = [i for i in starts if ev[i][2] == 1]
first = int(sys.argv[2]) if len(sys.argv) > 2 else 64
single = single[first:]
i0 = single[0]; ev1 = ev[i0:]
n = len(single)
print('tokens', n, 'ms per token', 1000 * (ev[-1][4] - ev[i0][4]) / n)
# reads by reason
why = defaultdict(int); used = defaultdict(int)
N = 257
ready = {}   # id -> when it was read as a forecast
plans = [e for e in ev1 if e[0] == 7]
count = defaultdict(int)
open_ = {}
for k, a, b, v, t in ev1:
    if k == 5: count['start', b] += 1; open_[a] = (b, False)
    if k == 6: count['end', b & 15] += 1; count['late'] += b == 17
    if k == 3: count['needed'] += 1
hope_used = hope_not = 0; waiting = {}
for k, a, b, v, t in ev1:
    if k == 5 and b == 1: waiting[a] = t
    if k == 7:
        s = set(int(x) for x in v)
        for x in list(waiting):
            if x in s: hope_used += 1; del waiting[x]
            elif x // N == a: hope_not += 1; del waiting[x]
print({str(k): round(v / n, 1) for k, v in count.items()})
print('forecasts that were read: used %.1f, not used %.1f per token' % (hope_used / n, hope_not / n))
# the scores of forecasts against the real ones
real = {}; tok = -1; dist = defaultdict(list)
guess = {}
for k, a, b, v, t in ev1:
    if k == 2 and a == 0: tok += 1; guess = {}
    if k == 1: guess[a, b] = v
    if k == 0:
        top = np.argsort(-v)[:7]; edge = (v[top[5]] + v[top[6]]) / 2
        for i in range(3):
            if (a, i) in guess:
                g = guess[a, i]; o = np.argsort(-g)[:7]; nxt = g[o[6]]
                dist[i].append((np.sqrt(np.mean((g[top] - v[top]) ** 2)), len(set(o[:6]) & set(top[:6])), v[top[0]] - edge, a))
for i in sorted(dist):
    d = np.array(dist[i]); print('distance', i, 'right %.2f of 6' % d[:, 1].mean(), 'error', d[:, 0].mean().round(4), 'spread', d[:, 2].mean().round(4))
