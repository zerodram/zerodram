import sys, numpy as np
sys.argv = ['x', sys.argv[1], sys.argv[2]]
src = open('logs.py').read().split('# reads by reason')[0]
exec(src)
# when do the extra reads happen, and are they used later?
last = None; where = []; use = {}; seq = []
for idx, (k, a, b, v, t) in enumerate(ev1):
    if k == 2: layer = a; 
    if k == 2 and a == 0: tok = tok + 1 if 'tok' in globals() else 0
    if k == 5 and b == 2: seq.append((tok, layer, a // 257, a % 257, idx))
print('extra', len(seq) / n)
print(seq[:30])
usedlater = 0
for tk, l, al, ae, idx in seq:
    for k, a, b, v, t in ev1[idx:]:
        if k == 7 and a == al and al * 257 + ae in v: usedlater += 1; break
        if k == 5 and a == al * 257 + ae and b != 2: break
print('used at any time later', usedlater / len(seq))
