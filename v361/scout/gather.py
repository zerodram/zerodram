"""The small table of words, and the statistics of the training texts."""
import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/pred', S + '/big/next/python']
start = time.time(); what = sys.argv[1]
if what == 'head':
    import zerodram as zd
    sys.argv = ['x']; src = open(S + '/t/pred/choose.py').read().split('for n in (32768')[0]; os.chdir(S + '/t/pred'); exec(src)
    ids, s = pick(65536, w_p=.6); ids = np.sort(ids); m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 8, 1, int(5e9))
    out = np.empty((65536, 2048), 'f2')
    big = 0
    for a in range(0, 2048, 64):
        x = np.zeros((64, 2048), 'f4'); x[np.arange(64), a + np.arange(64)] = 1; y = np.asarray(m.scores(x)); big = max(big, np.abs(y).max()); out[:, a:a + 64] = y[:, ids].T
    np.save('head.npy', out); np.save('ids.npy', ids.astype('i4')); np.save('often.npy', (s / s[:248044].sum())[ids].astype('f4')); print('largest', big, 'finite', np.isfinite(out).all(), 'size of a row', np.sqrt((out[::97].astype('f4')**2).sum(1)).mean(), round(time.time() - start, 1), 's')
else:
    from stats import *; from data import *
    order = np.load(S + '/t/mtpq/order.npy'); n = Net(Files(S + '/t/mtp/mtp.bin'), order)
    head = np.load(S + '/t/pred/head.npy').astype('f4'); w = np.fromfile(S + '/t/mtpq/w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile(S + '/t/mtpq/norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D)[:, order]; kappa = (w / n0).mean(0) * 4
    rng = np.random.default_rng(0); s = Sum(); half, part = [int(x) for x in what.split('/')]
    mats = {e: (n.m(e), n.d(e)) for e in range(E)}; print('weights read', round(time.time() - start, 1), 's', flush=True)
    def gradient(y):
        x = y * kappa; g = np.empty_like(x)
        for a in range(0, len(x), 256):
            q = x[a:a + 256] @ head.T; q -= q.max(1, keepdims=True); q = np.exp(q); q /= q.sum(1, keepdims=True); s('p', (q * (1 - q)).sum(0))
            take = np.minimum((np.cumsum(q, 1) < rng.random((len(q), 1))).sum(1), head.shape[0] - 1); g[a:a + 256] = q @ head - head[take]
        s('yy', x.T @ x)
        return g * kappa
    for f, name in CAL[half::part]:
        H, V, k, P = text(f, name); h = (n.front(H, V) @ n.F).reshape(-1, B, D); one_text(n, h, gradient, s, mats); print(name, len(H), round(time.time() - start, 1), 's', flush=True)
    np.savez(f'{S}/t/pred/stats-{half}.npz', **s)
