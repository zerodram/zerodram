import sys, tempfile, time, numpy as np; sys.path.insert(0, '$S/big/next/tests')
import eyes, hybrids, zerodram as zd; from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    a, b = Path(d) / 'm.zdram', Path(d) / 'm.eyes'; m = hybrids.hybrid(a, 0); rng = np.random.default_rng(1)
    for shape in (dict(), dict(dim=160, heads=4, patch=16, layers=3), dict(dim=128, heads=2, side=1, patch=4), dict(dim=64, heads=8, side=3, patch=8, most=40), dict(wide=.3, seed=5)):
        e = eyes.eye(b, a, **shape); r = eyes.EyeReference(e)
        for flags in (0, zd.SCALAR):
            with zd.Model(a, 3, flags) as x:
                x.eye(b)
                for h, w in ((64, 64), (100, 180), (300, 40)):
                    rgb = (127 + 60 * np.sin(np.arange(h)[:, None, None] / 9 + np.arange(w)[None, :, None] / 7 + np.arange(3)) + rng.integers(-40, 40, (h, w, 3))).clip(0, 255).astype('u1')
                    p = x.see(rgb); got, want = x.seen(p), r.see(rgb, p.rows, p.columns); err = np.sqrt(((got - want)**2).sum(1) / (want**2).sum(1)); print(shape, flags, (h, w), p[:2], p.fine, f'{np.median(err):.4f} {err.max():.4f} size {np.sqrt((want**2).mean()):.3f}')
