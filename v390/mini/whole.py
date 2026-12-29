"""How long all steps of a pass with guesses take: the pass, the choice of words, a guess, and the choice of its words. whole.py MODEL NET LAYERS"""
import os, sys, time
S = os.environ['S']; sys.path[:0] = [S + '/big/mini/python']
import numpy as np, zerodram as zd
path, net, L = sys.argv[1], sys.argv[2], int(sys.argv[3]); rng = np.random.default_rng(0)
def middle(f, n=14):
    t = []
    for _ in range(n): a = time.perf_counter(); f(); t.append(time.perf_counter() - a)
    return np.median(t[3:]) * 1e3
with zd.Model(path) as m:
    V = m.vocab if hasattr(m, 'vocab') else 1024
    ids = lambda k: rng.integers(0, V, k)
    out = {}
    for name in 'without', 'with':
        if name == 'with': m.flare(net)
        with m.session(4096) as s:
            s.append(ids(300))
            for k in 1, 2, 3, 4, 6, 8:
                h = s.append(ids(k), states=k) if name == 'without' else None
                out[name, k] = middle(lambda: s.append(ids(k)))
            if name == 'with':
                guess = {c: middle(lambda: s.ahead(5, c)) for c in (1, 2, 3, 5, 7)}
    x = rng.normal(size=(8, m.dim)).astype('f')
    pick = {k: middle(lambda: m.select(x[:k], 16)) for k in (1, 2, 3, 4, 6, 8)}
    print('pass, ms for 28 layers, without and with what the network keeps:', {k: (round(out['without', k] / L * 28, 1), round(out['with', k] / L * 28, 1)) for k in (1, 2, 3, 4, 6, 8)})
    print('choice of words:', {k: round(v, 2) for k, v in pick.items()}); print('guess:', {k: round(v, 2) for k, v in guess.items()})
