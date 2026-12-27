"""make.py OUT [ratios]: a file with the shape of DeepSeek V4 and few layers. The numbers are random, and all experts have the same weights."""
import os, sys, time; sys.path.insert(0, os.environ['TREE'] + '/tests')
import numpy as np, synthetic
from zerodram.large import expert
out = sys.argv[1]; ratios = tuple(int(i) for i in (sys.argv[2] if len(sys.argv) > 2 else '4,128,4').split(','))
class Rng:
    """Blocks with about three bits, like the real one."""
    def __init__(s, seed): s.r = np.random.default_rng(seed)
    def integers(s, a, b=None, size=None): return s.r.integers(*((3, 8) if (a, b) == (2, 9) else (a, b)), size)
    def __getattr__(s, name): return getattr(s.r, name)
real = synthetic.grid
def quick(rng, k, n, zeros=.1, wide=.02):
    """Columns of a smaller one again and again: random numbers for all would take minutes."""
    few = min(n, 256); w, kind = real(rng, k, few, zeros, 0); at = np.arange(n) % few
    return w[:, at], kind[:, at[::32] // 32]
synthetic.grid = quick
grab, t = {}, time.time()
write = synthetic.write_large
def keep(path, m, experts, positions, text): grab.update(m=m)
synthetic.write_large = keep
class Range:  # deep() makes its experts in a list: none there
    pass
import builtins
full = len(ratios) * 257
synthetic.range = lambda *a: builtins.range(0) if a == (full,) else builtins.range(*a)
old, np.random.default_rng = np.random.default_rng, lambda seed: Rng.__new__(Rng) if False else None
np.random.default_rng = old
make = synthetic.np.random.default_rng
class NpRandom: default_rng = staticmethod(lambda seed: Rng(seed))
class Np:
    random = NpRandom
    def __getattr__(s, name): return getattr(np, name)
synthetic.np = Np()
synthetic.deep('none', 1, dim=4096, hidden=2048, vocab=1024, positions=65536, heads=64, query=1024, rank=1024, experts=256, top=6, choice=512, ratios=ratios, hashed=0, calm=True)
m, rng = grab['m'], Rng(2)
print('layers', round(time.time() - t, 1), 's', flush=True)
noise = lambda *s: rng.normal(size=s).astype('f')
length = lambda q: np.sqrt((q.astype('d')**2).sum(0) + 1)
def matrix(k, n, size):
    w, kind = quick(rng, k, n); return w, kind, synthetic.half(size * np.exp(.3 * noise(n)) / length(w)), synthetic.half(.1 * noise(n))
f2 = lambda x: x.astype('f2').astype('f')
e = expert(matrix(4096, 4096, 2), matrix(2048, 4096, 1), np.concatenate([f2(.1 * noise(2048)), f2(np.exp(.2 * noise(2048)))]))
print('expert', round(time.time() - t, 1), 's', len(e), flush=True)
write(out, m, (e for _ in builtins.range(full)), 65536, None)
print('file', round(time.time() - t, 1), 's', os.path.getsize(out))
