"""How fine must the small table be? With the states of the original network."""
import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/pred', S + '/t/zl4', S + '/big/next/python']
from convert import *
order = np.load(S + '/t/mtpq/order.npy'); n = Net(Files(S + '/t/mtp/mtp.bin'), order)
w = np.fromfile(S + '/t/mtpq/w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile(S + '/t/mtpq/norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D)[:, order]; kappa = ((w / n0).mean(0) * 4).astype('f4')
os.chdir(S + '/t/pred'); s = np.load('stats-0.npz'); ids = np.load('ids.npy'); head = np.load('head.npy').astype('f4'); often = np.load('often.npy')
E_ = [(n.m(e), n.d(e)) for e in range(257)]
def states(H, V):
    X = (n.front(H, V) @ n.F).reshape(-1, B, D)
    x, w_ = n.first(X); X = X + (n.attention(x @ n.A) @ n.O)[:, None] * w_[..., None]
    z, w_ = n.second(X); i, g = n.route(z @ n.R); o = np.zeros_like(z)
    for e, (r, c) in enumerate(groups(i)):
        if len(r): o[r] += gated(z[r] @ E_[e][0]) @ E_[e][1] * g[r, c][:, None]
    return n.last(X + o[:, None] * w_[..., None])[0] * kappa
t0 = time.time()
train = [states(*text(*t)[:2]) for t in CAL]; tests = [(text(*t)[2:], states(*text(*t)[:2])) for t in ANSWERS]
print('states', round(time.time() - t0, 1), flush=True)
np.savez('states.npz', train=np.concatenate(train), **{f'y{i}': y for i, (_, y) in enumerate(tests)}, **{f'k{i}': k[0] for i, (k, _) in enumerate(tests)}, P=[k[1] for k, _ in tests])
