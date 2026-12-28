"""sim.py TRACE [MB]: which cache would hold what the tokens read from the file"""
import sys, numpy as np
from collections import OrderedDict
x = np.fromfile(sys.argv[1], 'i4'); MB = float(sys.argv[2]) if len(sys.argv) > 2 else 513
rows, i = [], 0
while i < len(x):
    l, r, pos, n = x[i:i + 4]; rows.append((int(l), int(r), int(pos), x[i + 4:i + 4 + n])); i += 4 + n
layers = sorted({r[0] for r in rows}); L = len(layers)
print(len(rows), 'rows', L, 'layers', 'positions', rows[0][2], '..', rows[-1][2])
# passes: a new one begins when the layer goes back to the first
for name, per, size in ('parts of 32 tokens', 8, 33280), ('16 tokens', 4, 16640), ('8 tokens', 2, 8320), ('groups of 4', 1, 4160):
    room = int(MB * 1e6 / size); lru = OrderedDict(); miss = need = 0; skip = 60 * L; seen = 0; pages = 0
    for k, (l, r, pos, g) in enumerate(rows):
        u = np.unique(g[g < (pos - 2048) // 4] // per)
        late = k >= skip
        new = []
        for v in u.tolist():
            key = (l, v)
            if key in lru: lru.move_to_end(key)
            else:
                lru[key] = 1; new.append(v)
                if len(lru) > room: lru.popitem(last=False)
        if late: miss += len(new); need += len(u); seen += 1; pages += len({v * per // 8 for v in new})
    t = seen / L
    print(f'{name:20s} capacity {room:7d}: per token {need / t:7.0f} wanted, {miss / t:6.0f} missing ({miss / need:.1%}), in {pages / t:6.0f} parts, {miss * size / t / 1e6:6.2f} MB')
