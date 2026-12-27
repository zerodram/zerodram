import os, sys
T = '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/tests'; sys.path.insert(0, T)
import numpy as np, zerodram as zd, hybrids, synthetic, test_neural as t
from test_engine import tokens
from pathlib import Path
F = Path('/private/tmp/claude-501/s/054643510231/scratchpad/t/far'); N = 12000; ids = tokens(5, N + 8)
for make, shape, limits in ((hybrids.hybrid, t.HYBRIDS['mixed'], (165, 170, 175, 180)), (synthetic.large, t.LARGE['experts'], (165, 170, 175, 180)), (synthetic.deep, t.DEEP['older'], (290, 300, 310, 320, 330))):
    p = F / 'three.zdram'; make(p, 60, calm=True, positions=1 << 14, **shape)
    with zd.Model(p, 1, 0, 1) as m: least = m.stats()['least']
    for more in limits:
        print(make.__name__, more, flush=True)
        with zd.Model(p, 3, 64, least + (more << 20)) as m, m.session(N + 8) as s: s.append(ids[:-8]); print(m.stats()['neural'], flush=True)
