"""finish.py TRAINED TABLE OUT.pickle [option=value ...]: importance of the numbers of the trained layer, then fitting and rounding. TRAINED - : the original weights."""
import os, sys, time, glob, pickle, numpy as np
S = os.environ['S']; HERE = S + '/t/again/'; sys.path[:0] = [S + '/t/pred', HERE]; name, table, to = sys.argv[1:4]; more = sys.argv[4:]; sys.argv = ['x']
from stats import *; import convert as C
start = time.time(); log = lambda *x: print(f'{time.time() - start:6.1f} s ', *x, flush=True)


class Trained(Net):
    def __init__(self, path):
        order = np.load(S + '/t/mtpq/order.npy'); super().__init__(Files(S + '/t/mtp/mtp.bin'), order); self.base = np.argsort(pairs(np.arange(HIDDEN))); self.M = None
        if path == '-': return
        z = np.load(path + '.npz'); self.nh, self.ne, self.F, self.A, self.O, self.R = (z[k] for k in ('nh', 'ne', 'F', 'A', 'O', 'R'))
        for g, x in zip('120', (self.first, self.second, self.last)): x.n, x.down, x.up = z['n' + g], z['d' + g], z['u' + g]
        self.M, self.D = np.load(path + '.m.npy', mmap_mode='r'), np.load(path + '.d.npy', mmap_mode='r')

    def m(self, e): return super().m(e) if self.M is None else np.asarray(self.M[e]).astype('f4')[:, self.base[pairs(self.hidden[e])]]
    def d(self, e): return super().d(e) if self.M is None else np.asarray(self.D[e]).astype('f4')[self.hidden[e]]


n = Trained(HERE + name if name != '-' else '-'); V = np.memmap(HERE + 'vectors.f16', '<f2', 'r').reshape(-1, D); T = HERE + table + '/'
def text(where, t, most=10**9, trail=64):
    f = HERE + where; k = np.fromfile(f'{f}/t-{t}.i32', 'i4'); P = len(np.fromfile(f'{f}/p-{t}.i32', 'i4')); a = max(0, P - 1 - trail); k, P = k[a:a + most], P - a
    H = np.asarray(np.memmap(f'{f}/s-{t}.f16', '<f2', 'r').reshape(-1, 4, D)[a:a + len(k) - 1]).astype('f4'); return H, np.asarray(V[k[1:]]).astype('f4'), k, P
o = dict(step=1e-4, dense=1., damp=.1, pull=.3, prior=1024, router=.125, table=1e-4, floor=2e-6, share=.07, tokens=17000) | {k: float(v) for k, v in (x.split('=') for x in more)}; o['ids'] = np.load(T + 'ids.npy')
head, often = np.load(T + 'head.npy').astype('f4'), np.load(T + 'often.npy'); w = np.fromfile(S + '/t/mtpq/w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile(S + '/t/mtpq/norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D)[:, n.order]; kappa = ((w / n0).mean(0) * 4).astype('f4')
tests = [text('test', t, trail=10**9) for t in ('foto', 'code', 'tabella', 'story', 'riassunto')]; rng = np.random.default_rng(1); texts, size = [], 0
own = [('own', os.path.basename(f)[2:-4], 600) for f in sorted(glob.glob(HERE + 'own/t-*.i32'))]; own = [own[i] for i in rng.permutation(len(own))]; old = [('cal', os.path.basename(f)[2:-4], 600 if '/t-a-' in f else 300) for f in sorted(glob.glob(HERE + 'cal/t-*.i32'))]
for x in old + own:  # the older texts in many languages, then own answers
    if size < o['tokens']: texts.append(text(*x)); size += len(texts[-1][0])
log(len(texts), 'texts', size, 'tokens')
s, rng = Sum(), np.random.default_rng(0); mats = {e: (n.m(e), n.d(e)) for e in range(E)}; log('weights')
def gradient(y):
    x = y * kappa; g = np.empty_like(x)
    for a in range(0, len(x), 256):
        q = x[a:a + 256] @ head.T; q -= q.max(1, keepdims=True); q = np.exp(q); q /= q.sum(1, keepdims=True); s('p', (q * (1 - q)).sum(0))
        take = np.minimum((np.cumsum(q, 1) < rng.random((len(q), 1))).sum(1), head.shape[0] - 1); g[a:a + 256] = q @ head - head[take]
    s('yy', x.T @ x); return g * kappa
for H, v, k, P in texts: h = (n.front(H, v) @ n.F).reshape(-1, B, D); one_text(n, h, gradient, s, mats)
del mats; log('importance')
out = C.convert(o, texts, tests, dict(s), n, head, often, kappa); pickle.dump(out | dict(ids=o['ids'], options={k: v for k, v in o.items() if k != 'ids'}), open(HERE + to, 'wb'), 4); log('done')
