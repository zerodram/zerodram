"""parts.py: small models of the three kinds with limits that are too small for the whole text."""
import os, sys, time
T = '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/tests'; sys.path.insert(0, T)
import numpy as np, zerodram as zd, hybrids, synthetic
from test_engine import largest_error, tokens
from pathlib import Path
F = Path('/private/tmp/claude-501/s/054643510231/scratchpad/t/far'); N = 12000
M = dict(mixed=(hybrids.hybrid, dict(looks=(0, 1, 0, 1), dim=128, hidden=64, share=.2)), experts=(synthetic.large, dict(experts=64, top=8, kv=2, heads=4, dim=256, two=False)),
         dense=(synthetic.large, dict(experts=0, kv=2, heads=4, hidden=256)), older=(synthetic.deep, dict(choice=100, share=.2)))
ids = tokens(5, N + 8)
for name, (make, shape) in M.items():
    p = F / f'{name}.zdram'
    if not p.exists(): make(p, 60, calm=True, positions=1 << 14, **shape)
    with zd.Model(p, None, 0, 1) as m: least = m.stats()
    want = None
    for more in [0] + [int(x) for x in sys.argv[1:]]:
        with zd.Model(p, None, 64, least['least'] + (more << 20) if more else 0) as m, m.session(N + 8) as s:
            t = time.time(); h = s.append(ids[:-8]); t = time.time() - t; st = m.stats()
            want = h if want is None else want
            print(name, 'limit', more, 'helped', st['neural'], 'of', N, 'error %.4f' % float(largest_error(h[None], want[None])[0]), f'{t:.2f} s', flush=True)
