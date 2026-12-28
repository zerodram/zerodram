"""sim3.py TRACE: the best size of the cache for units of 16 tokens: time of the reads (12.5 us each) against that of the experts that have no place (3.2 ms for each GB and token)"""
import sys, numpy as np
from collections import OrderedDict
x = np.fromfile(sys.argv[1], 'i4'); per = 4
rows, i = [], 0
while i < len(x):
    l, r, pos, n = x[i:i + 4]; rows.append((int(l), int(r), int(pos), x[i + 4:i + 4 + n])); i += 4 + n
layers = sorted({r[0] for r in rows}); L = len(layers)
us = [np.unique(g[g < (pos - 2048) // 4] // per).tolist() for l, r, pos, g in rows]
print(len(rows) // L, 'rows at', rows[0][2])
for MB in 64, 128, 256, 384, 512, 768, 1024, 1536, 2048:
    room = int(MB * 1e6 / (per * 4096)); lru = OrderedDict(); seen = miss = 0
    for k, (l, r, pos, g) in enumerate(rows):
        for v in us[k]:
            key = l, v
            if key in lru: lru.move_to_end(key)
            else:
                lru[key] = 1; miss += k >= 60 * L
                if len(lru) > room: lru.popitem(last=False)
        seen += k >= 60 * L
    t = seen / L; print(f'{MB:5d} MB: {miss / t:5.0f} reads per token, {miss / t * .0125:5.2f} ms + experts {MB / 1000 * 3.2:5.2f} ms = {miss / t * .0125 + MB / 1000 * 3.2:5.2f} ms')
