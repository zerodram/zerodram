"""shape.py NAME...: which measure of Muse breaks the engine? Random models with one large measure each, against the slow reference"""
import os, sys, time
import numpy as np
T = os.environ['TREE']; sys.path[:0] = [T + '/tests', T + '/python']
import synthetic, zerodram as zd
from synthetic import GATED, CLOSED
D = os.environ['OUT']; MUSE = dict(experts=0, ways=GATED | CLOSED, calm=not os.environ.get('WILD'), positions=2048, muse=dict(least=1e-8, cap=20., free=4), window=300)
K = dict(small=dict(dim=192, hidden=256, layers=4, heads=16, kv=1, head=128),
    kv2=dict(dim=192, hidden=256, layers=4, heads=32, kv=2, head=128),
    layers=dict(dim=192, hidden=128, layers=52, heads=2, kv=1, head=128),
    hidden=dict(dim=192, hidden=19968, layers=2, heads=4, kv=2, head=128),
    hidden16=dict(dim=192, hidden=16384, layers=2, heads=4, kv=2, head=128),
    dim=dict(dim=6656, hidden=128, layers=2, heads=4, kv=2, head=128),
    both=dict(dim=6656, hidden=1024, layers=2, heads=32, kv=2, head=128),
    vocab=dict(dim=192, hidden=128, layers=2, heads=2, kv=1, head=128, vocab=202048))
for name in sys.argv[1:] or K:
    t0 = time.time(); p = f'{D}/{name}.zdram'; m = synthetic.large(p, 7, **(MUSE | K[name])); ids = np.random.default_rng(1).integers(0, K[name].get('vocab', 1024), 24); r = synthetic.LargeReference(m); want = np.asarray(r.run(ids)[0] if isinstance(r.run(ids[:1]), tuple) else r.run(ids)); t1 = time.time()
    with zd.Model(p, 6) as z:
        with z.session(400) as s: a = zd.run([(s, ids)])[0]
        with z.session(400) as s: b = np.stack([s.append(ids[i:i + 1]) for i in range(len(ids))])
        far = lambda x: np.abs(x - want).max(1) / np.abs(want).max(1); q = z.scores(a[-2:]); w = np.stack([r.scores(h) for h in want[-2:]])
        print(f'{name:9s} together: median {np.median(far(a)):.1e} worst {far(a).max():.1e} | alone: median {np.median(far(b)):.1e} worst {far(b).max():.1e} | same bits {np.array_equal(a, b)} | scores {np.abs(q - w).max() / np.abs(w).max():.1e} | {t1 - t0:.0f} + {time.time() - t1:.0f} s', flush=True)
    ids.astype('<i8').tofile(p + '.ids'); a.astype('<f4').tofile(p + '.arm')
