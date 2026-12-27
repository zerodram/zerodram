"""Importance of the outputs of all matrices of the predictor, moments of their inputs, an order of the hidden units."""
import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/pred']
from net import *


def level(x, axis):
    return np.log2(np.sqrt((x * x).mean(axis)) + 1e-12)


def nest(first, second, n):
    """An order for a dimension with two uses: sorted by `first`, then every group of `n` sorted by `second`."""
    x = np.argsort(first, kind='stable').reshape(-1, n)
    return np.take_along_axis(x, np.argsort(second[x], 1, 'stable'), 1).ravel()


def fisher(g, floor=.1):
    return g + floor * g.mean(-1, keepdims=True)


def spread(second, mean):
    v = np.maximum(second - mean * mean, 0)
    return np.sqrt(v + .01 * v.mean())[:, None]


def one_text(n, h, gradient, add, mats=None):
    """Forwards from the states behind the first matrix, and backwards. gradient(y): of the result. add(name, x, index=...): sums.
    mats: experts that are already loaded."""
    k1, k2, k3, ka = {}, {}, {}, {}
    load = (lambda e: mats[e]) if mats else (lambda e: (n.m(e), n.d(e)))
    x, w1 = n.first(h, k1)
    a = n.attention(x @ n.A, ka)
    f1 = a @ n.O
    h1 = h + f1[:, None] * w1[..., None]
    z, w2 = n.second(h1, k2)
    idx, share = n.route(z @ n.R)
    rows, inner, f = groups(idx), {}, np.zeros_like(z)
    for e, (r, c) in enumerate(rows):
        if len(r):
            M, W = load(e)
            y = z[r] @ M
            v = gated(y)
            out = v @ W
            f[r] += out * share[r, c][:, None]
            inner[e] = y, v, out
    h2 = h1 + f[:, None] * w2[..., None]
    y, _ = n.last(h2, k3)
    gH, gd0, gu0 = n.last.back(k3, gradient(y))
    add('down0', (gd0**2).sum(0)), add('up0', (gu0**2).sum(0))
    # the experts
    g, gz, gw = (gH * w2[..., None]).sum(1), np.zeros_like(z), np.zeros_like(share)
    for e, (yy, v, out) in inner.items():
        r, c = rows[e]
        M, W = load(e)
        s, gr = share[r, c][:, None], g[r]
        gw[r, c] = (gr * out).sum(1)
        add('gd', ((s * gr)**2).sum(0), e), add('hid', (v * v).sum(0), e), add('uses', len(r), e), add('power', (s * s).sum(), e)
        b = (gr * s @ W.T).reshape(len(r), -1, 16)
        a_, u = (x_[:, :, 0] if i == 0 else x_[:, :, 1] for i, x_ in enumerate((yy.reshape(len(r), -1, 2, 16),) * 2))
        up = sig(a_)
        x_ = np.stack([b * u * slope(a_, up), b * a_ * up], 2).reshape(len(r), -1)
        add('gm', (x_ * x_).sum(0), e)
        gz[r] += x_ @ M.T
    gl = n.back_route(share, gw)
    full = np.zeros((len(z), n.R.shape[1]), 'f4')
    np.put_along_axis(full, idx, gl.astype('f4'), 1)
    add('gr', (full**2).sum(0))
    b, gd2, gu2 = n.second.back(k2, gz + full @ n.R.T, (gH * f[:, None]).sum(-1))
    gH = gH + b
    add('down2', (gd2**2).sum(0)), add('up2', (gu2**2).sum(0))
    # the attention
    g = (gH * w1[..., None]).sum(1)
    add('gx', (g * g).sum(0))
    ga = n.back_attention(ka, g @ n.O.T)
    add('ga', (ga * ga).sum(0))
    index = np.zeros((len(z), n.A.shape[1] - ga.shape[1]), 'f4')
    b, gd1, gu1 = n.first.back(k1, np.concatenate([ga, index], 1) @ n.A.T, (gH * f1[:, None]).sum(-1))
    gH = gH + b
    add('down1', (gd1**2).sum(0)), add('up1', (gu1**2).sum(0)), add('front', (gH**2).sum((0, 1))), add('both', (gH.sum(1)**2).sum(0))
    for i, v in (('1', x), ('2', z), ('4', a)):
        add('z' + i, (v * v).sum(0)), add('u' + i, v.sum(0))
    add('N', len(z))
    return y, gH, idx


class Sum(dict):
    def __call__(self, name, x, e=None):
        x = np.asarray(x, 'd')
        if e is None:
            self[name] = self.get(name, 0) + x
        else:
            if name not in self:
                self[name] = np.zeros((E, *x.shape))
            self[name][e] += x


if __name__ == '__main__':  # finite differences
    from data import *
    order = np.load(S + '/t/mtpq/order.npy'); n = Net(Files(S + '/t/mtp/mtp.bin'), order)
    H, V, k, P = text(*ANSWERS[0]); H, V = H[60:100].astype('d'), V[60:100].astype('d')
    h = (n.front(H, V) @ n.F).reshape(-1, B, D); rng = np.random.default_rng(0); R = rng.normal(size=(len(h), D)); mats = {e: (n.m(e).astype('d'), n.d(e).astype('d')) for e in range(E)}
    s = Sum(); y, gH, idx = one_text(n, h, lambda y: R, s, mats)
    fixed = idx
    way = n.route
    def held(y, least=0):  # the same experts
        q = np.take_along_axis(y, fixed[:, :TOP], 1); q = np.exp(q - q.max(1, keepdims=True)); q /= q.sum(1, keepdims=True); return fixed, np.concatenate([q, sig(y[:, E - 1:E])], 1)
    n.route = held
    for seed in range(3):
        d = np.random.default_rng(seed + 1).normal(size=h.shape) * np.abs(h).mean() * 1e-4
        a, b = ((one_text(n, h + t * d, lambda y: R, Sum(), mats)[0] * R).sum() for t in (1, -1)); print('measured', (a - b) / 2, 'by the gradient', (gH * d).sum())
