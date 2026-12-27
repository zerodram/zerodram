"""small.py N MEMORY...: a small random model of the kind of Qwen4 reads a text of N tokens."""
import os, sys, time, tempfile
sys.path.insert(0, '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/tests')
import numpy as np, zerodram as zd, hybrids
from pathlib import Path
N = int(sys.argv[1]); P = Path('/private/tmp/claude-501/s/054643510231/scratchpad/t/far/small.zdram')
if not P.exists(): hybrids.hybrid(P, 3, looks=(1, 0), vocab=1024, calm=True, positions=1 << 16)
ids = np.random.default_rng(3).integers(0, 1024, N)
for mem in map(int, sys.argv[2:]):
    with zd.Model(P, None, 64, mem) as m, m.session(N + 8) as s:
        t = time.time(); s.append(ids); print(mem, 'helped', m.stats()['neural'], 'of', N, f'{time.time() - t:.1f} s', flush=True)
