"""sim2.py TRACE MB: how many of the parts that are missing could be known before: from the layer before, the same token, or from neighbours of what was read last"""
import sys, numpy as np
from collections import OrderedDict
x = np.fromfile(sys.argv[1], 'i4'); MB = float(sys.argv[2]); per = int(sys.argv[3]) if len(sys.argv) > 3 else 4
rows, i = [], 0
while i < len(x):
    l, r, pos, n = x[i:i + 4]; rows.append((int(l), int(r), int(pos), x[i + 4:i + 4 + n])); i += 4 + n
layers = sorted({r[0] for r in rows}); L = len(layers)
room = int(MB * 1e6 / (per * 4096)); lru = OrderedDict(); seen = 0; miss = 0
hit = dict(before=0, two=0, next=0, prev=0, freq=0); cost = dict(before=0, two=0, next=0, prev=0)
last = {}  # (token, layer) -> units
count = {}
for k, (l, r, pos, g) in enumerate(rows):
    a = layers.index(l); u = np.unique(g[g < (pos - 2048) // 4] // per); s = set(u.tolist())
    absent = {v for v in s if (l, v) not in lru}
    late = k >= 60 * L
    if late:
        seen += 1; miss += len(absent)
        for name, d in ('before', 1), ('two', 2):
            c = last.get((pos, a - d), set()); c2 = {v for v in c if (l, v) not in lru}
            hit[name] += len(absent & c2); cost[name] += len(c2)
        c = {v + 1 for v in last.get((pos - 1, a), set())}; c2 = {v for v in c if (l, v) not in lru}
        hit['next'] += len(absent & c2); cost['next'] += len(c2)
    last[pos, a] = s
    for v in s:
        if (l, v) in lru: lru.move_to_end((l, v))
        else:
            lru[l, v] = 1
            if len(lru) > room: lru.popitem(last=False)
t = seen / L
print(f'per token {miss / t:.0f} missing;', '; '.join(f'{n}: {hit[n] / t:.0f} of them among {cost[n] / t:.0f} more reads' for n in cost if cost[n]))
