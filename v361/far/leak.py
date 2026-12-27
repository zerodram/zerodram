"""leak.py: many long texts one after the other in one program: does its memory grow? Small random models, the real neural engine."""
import os, re, subprocess, sys, tempfile, time
from pathlib import Path
T = '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/tests'; sys.path.insert(0, T); os.chdir(T)
import numpy as np, hybrids, synthetic, zerodram as zd
def footprint():
    s = subprocess.run(['footprint', '-p', str(os.getpid()), '--noCategories'], capture_output=True, text=True).stdout
    m = re.search(r'phys_footprint: ([\d.]+) (KB|MB|GB)', s) or re.search(r'Footprint: ([\d.]+) (KB|MB|GB)', s); return float(m.group(1)) * {'KB': 1e-3, 'MB': 1, 'GB': 1e3}[m.group(2)] if m else -1
rng = np.random.default_rng(1)
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    hybrids.hybrid(d / 'hybrid.zdram', 60, positions=8192); synthetic.large(d / 'large.zdram', 71, calm=True, positions=8192); synthetic.deep(d / 'deep.zdram', 80, positions=8192)
    for name in 'hybrid', 'large', 'deep':
        with zd.Model(d / f'{name}.zdram', None, 64) as m:
            line = []
            for i in range(61):
                n = int(rng.integers(2100, 6000))
                with m.session(n + 8) as s: s.append(rng.integers(0, 1000, n))
                if i % 10 == 0: time.sleep(.3); line.append(footprint())
            print(name, 'MB after 1, 11, 21, ... texts:', line, 'helped', m.stats()['neural'], flush=True)
