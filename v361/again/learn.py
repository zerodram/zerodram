"""The layer that guesses learns from the model: forwards, backwards and steps, in numpy. Vectors are in the order of the file."""
import os, sys, time, glob, numpy as np
S = os.environ['S']; HERE = S + '/t/again/'; sys.path[:0] = [S + '/t/pred']
from net import *

import collections, ctypes
LEAST, TRAIL = .07, 64
import threading
lock = threading.Lock()
gemm = ctypes.CDLL('/System/Library/Frameworks/Accelerate.framework/Accelerate').cblas_sgemm
gemm.argtypes = [ctypes.c_int] * 6 + [ctypes.c_float, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_void_p, ctypes.c_int]; gemm.restype = None


def add(C, X, Y, f=1.):
    """C += f X'Y, in place."""
    X, Y = np.ascontiguousarray(X, 'f4'), np.ascontiguousarray(Y, 'f4')
    with lock: gemm(101, 112, 111, X.shape[1], Y.shape[1], len(X), f, X.ctypes.data, X.shape[1], Y.ctypes.data, Y.shape[1], 1., C.ctypes.data, C.shape[1])


def plus(C, x):
    with lock: C += x


def turned(x, at, way=1):
    """x [T, heads, dimensions], at [T]: positions."""
    a = np.asarray(at)[:, None] / 1e7 ** (np.arange(32) / 32.)
    c, s = (f(a).astype('f4').reshape(-1, 1, 2, 16) for f in (np.cos, np.sin))
    y = x[..., :64].reshape(*x.shape[:-1], 2, 2, 16)
    u, v = y[..., 0, :], y[..., 1, :] * way
    z = np.stack([u * c - v * s, (v * c + u * s) * way], -2).reshape(*x.shape[:-1], 64)
    return np.concatenate([z, x[..., 64:]], -1)


class Learner:
    GATES = '120'

    def __init__(self, files=None, saved=None):
        order = np.load(S + '/t/mtpq/order.npy')
        n = self.n = Net(files or Files(S + '/t/mtp/mtp.bin'), order)
        self.W = W = dict(nh=n.nh.copy(), ne=n.ne.copy(), F=n.F, A=n.A, O=n.O, R=n.R)
        for g, x in zip(self.GATES, (n.first, n.second, n.last)): W.update({'n' + g: x.n.copy(), 'd' + g: x.down, 'u' + g: x.up})
        self.M, self.D = np.empty((E, D, 2 * HIDDEN), 'f4'), np.empty((E, HIDDEN, D), 'f4')
        for e in range(E): self.M[e], self.D[e] = n.m(e), n.d(e)
        if saved: self.load(saved)
        self.first = {k: float(np.sqrt((v * v).mean())) for k, v in W.items()}
        self.size = [np.sqrt((self.M[e] ** 2).mean()) for e in range(E)], [np.sqrt((self.D[e] ** 2).mean()) for e in range(E)]
        w = np.fromfile(S + '/t/mtpq/w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile(S + '/t/mtpq/norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D)[:, order]
        self.wait = collections.defaultdict(list); self.kappa = ((w / n0).mean(0) * 4).astype('f4')

    def load(self, path):
        z = np.load(path + '.npz')
        for k in self.W: self.W[k][...] = z[k]
        if os.path.exists(path + '.m.npy'): self.M[...], self.D[...] = np.load(path + '.m.npy', mmap_mode='r'), np.load(path + '.d.npy', mmap_mode='r')

    def save(self, path, experts=True):
        np.savez(path + '.npz', **self.W)
        if experts: np.save(path + '.m.npy', self.M.astype('f2')), np.save(path + '.d.npy', self.D.astype('f2'))

    # a gate
    def gate(self, g, H, t):
        W, T = self.W, len(H); r = size(H); u = (H / r).reshape(T, -1); f = u * W['n' + g]; y = f @ W['d' + g]; v = sig(y[:, :RANK]); a = y[:, :RANK] * v; s = sig(a @ W['u' + g])
        t[g] = H, r, u, f, y, v, a, s
        return (f * s).reshape(T, B, D).mean(1), 2 * sig(y[:, RANK:RANK + B]) if g != '0' else None

    def gate_back(self, g, t, gx, gw, G):
        W = self.W; H, r, u, f, y, v, a, s = t[g]; q = np.tile(gx / B, (1, B)); gu = q * f * s * (1 - s); gy = np.zeros_like(y); gy[:, :RANK] = gu @ W['u' + g].T * (v * (1 + y[:, :RANK] * (1 - v)))
        if gw is not None: w = sig(y[:, RANK:RANK + B]); gy[:, RANK:RANK + B] = gw * 2 * w * (1 - w)
        add(G['u' + g], a, gu); add(G['d' + g], f, gy); q = q * s + gy @ W['d' + g].T; plus(G['n' + g], (q * u).sum(0)); q = (q * W['n' + g]).reshape(H.shape)
        return (q - H * ((q * H).mean(-1, keepdims=True) / (r * r))) / r

    # attention. parts: texts as slices. past, for the later guesses of a line: for every text the keys and values of all its first guesses, the row of the first guess of
    # every line, and keys and values of the guesses in between
    def attention(self, x, parts, depth, past, t):
        y = x @ self.W['A']; q, k, v, g = self.n.split(y); s = Q // G_; o = np.empty_like(q); t['at'] = y, q, k, v, g; heads, now = [], []
        uq, uk = unit(q) * self.n.qn, unit(k) * self.n.kn; up = lambda z: np.repeat(z, s, 0)
        for i, p in enumerate(parts):
            T = p.stop - p.start; at = np.arange(T) if past is None else past[i][2] + depth; a, b = turned(uq[p], at).transpose(1, 0, 2), turned(uk[p], at); now.append((b, v[p]))
            if past is None:
                w = a @ up(b.transpose(1, 2, 0)) / 16; w[:, np.triu(np.ones((T, T), bool), 1)] = -np.inf; w = np.exp(w - w.max(-1, keepdims=True)); w /= w.sum(-1, keepdims=True)
                z = w @ up(v[p].transpose(1, 0, 2))
            else:
                b0, v0, row, line = past[i]; L = len(b0); w = a @ up(b0.transpose(1, 2, 0)) / 16; w[:, np.arange(L)[None] > row[:, None]] = -np.inf
                w = np.concatenate([w] + [(a * up(kk.transpose(1, 0, 2))).sum(-1, keepdims=True) / 16 for kk, _ in line + [now[-1]]], 2); w = np.exp(w - w.max(-1, keepdims=True)); w /= w.sum(-1, keepdims=True)
                z = w[:, :, :L] @ up(v0.transpose(1, 0, 2))
                for l, (_, vv) in enumerate(line + [now[-1]]): z += w[:, :, L + l:L + l + 1] * up(vv.transpose(1, 0, 2))
            o[p] = z.transpose(1, 0, 2); heads.append((a, b, w, at))
        t['heads'], t['past'], t['o'], t['sg'] = heads, past, o, sig(g)
        return (o * t['sg']).reshape(len(x), -1), now

    def attention_back(self, t, x, parts, gx, G):
        y, q, k, v, g = t['at']; s, sg, o = Q // G_, t['sg'], t['o']; gx = gx.reshape(len(x), Q, HD); go, gg = gx * sg, gx * o * sg * (1 - sg); gq, gk, gv = np.zeros_like(q), np.zeros_like(k), np.zeros_like(v)
        up = lambda z: np.repeat(z, s, 0); down = lambda z: z.reshape(G_, s, *z.shape[1:]).sum(1).transpose(1, 0, 2)
        for i, ((a, b, w, at), p) in enumerate(zip(t['heads'], parts)):
            h = go[p].transpose(1, 0, 2); mean = (h * o[p].transpose(1, 0, 2)).sum(-1, keepdims=True)
            if t['past'] is None:
                gp = w * (h @ up(v[p].transpose(1, 0, 2)).transpose(0, 2, 1) - mean) / 16; gv[p] = down(w.transpose(0, 2, 1) @ h); qq, kk = gp @ up(b.transpose(1, 0, 2)), down(gp.transpose(0, 2, 1) @ a)
            else:  # keys and values of earlier guesses stay as they are
                b0, v0, row, line = t['past'][i]; L = len(b0); gp = w[:, :, :L] * (h @ up(v0.transpose(1, 0, 2)).transpose(0, 2, 1) - mean) / 16; qq = gp @ up(b0.transpose(1, 0, 2))
                for l, (kb, vb) in enumerate(line + [(b, v[p])]):
                    gl = w[:, :, L + l:L + l + 1] * ((h * up(vb.transpose(1, 0, 2))).sum(-1, keepdims=True) - mean) / 16; qq += gl * up(kb.transpose(1, 0, 2))
                kk = down(gl * a); gv[p] = down(w[:, :, -1:] * h)
            gq[p], gk[p] = back(q[p], turned(qq.transpose(1, 0, 2), at, -1) * self.n.qn), back(k[p], turned(kk, at, -1) * self.n.kn)
        a = np.concatenate([z.reshape(len(x), -1) for z in (gq, gk, gv, gg)], 1); gy = np.zeros_like(y); gy[:, :a.shape[1]] = a; add(G['A'], x, gy)
        return gy @ self.W['A'].T

    def forward(self, H, V, parts, depth=0, past=None):
        """H [N, 4, D]: states, V [N, D]: vectors of the tokens after them. Returns the last state, the states for a next guess, keys and values, and all that the way back needs."""
        W, t, N = self.W, {}, len(H); rh = size(H); uh = H / rh; rv = size(V); uv = V / rv; hs = (uh * W['nh']).reshape(-1, D); vs = uv * W['ne']
        h = (hs @ W['F'][:D]).reshape(N, B, D) + (vs @ W['F'][D:])[:, None]; t['in'] = uh, uv, hs, vs
        x, w1 = self.gate('1', h, t); t['at x'] = x; a, now = self.attention(x, parts, depth, past, t); f1 = a @ W['O']; h = h + f1[:, None] * w1[..., None]; t['a'] = a, f1, w1
        z, w2 = self.gate('2', h, t); i, share = self.n.route(z @ W['R'], LEAST); f = np.zeros_like(z); inner = []
        for e, (r, c) in enumerate(groups(i)):
            g = share[r, c]; on = g > 0
            if on.any():
                r, c, g = r[on], c[on], g[on][:, None]; zr = z[r]; y = zr @ self.M[e]; v = gated(y); out = v @ self.D[e]; f[r] += out * g; inner.append((e, r, c, g, zr, y, v, out))
        t['x'] = z, i, share, f, w2, inner; h = h + f[:, None] * w2[..., None]
        y, _ = self.gate('0', h, t)
        return y, h, now, t

    def backward(self, t, parts, gy, G, rate=0):
        """gy: gradient of the last state. rate: the experts learn at once."""
        W = self.W; gH = self.gate_back('0', t, gy, None, G); z, i, share, f, w2, inner = t['x']; g = (gH * w2[..., None]).sum(1); gz, gw = np.zeros_like(z), np.zeros_like(share)
        for e, r, c, s, zr, yy, v, out in inner:
            gr = g[r]; gw[r, c] = (gr * out).sum(1); gr = gr * s; b = (gr @ self.D[e].T).reshape(len(r), -1, 16); y = yy.reshape(len(r), -1, 2, 16); a, u = y[:, :, 0], y[:, :, 1]; up = sig(a)
            x = np.stack([b * u * (up * (1 + a * (1 - up))), b * a * up], 2).reshape(len(r), -1); gz[r] += x @ self.M[e].T
            if rate:
                for k, X_, Y_ in (('M', zr, x), ('D', v, gr)): self.wait[(k, e)].append((X_, Y_))
        full = np.zeros((len(z), W['R'].shape[1]), 'f4'); np.put_along_axis(full, i, self.n.back_route(share, gw).astype('f4'), 1); add(G['R'], z, full)
        gH = gH + self.gate_back('2', t, gz + full @ W['R'].T, (gH * f[:, None]).sum(-1), G); a, f1, w1 = t['a']; g = (gH * w1[..., None]).sum(1); add(G['O'], a, g)
        gx = self.attention_back(t, t['at x'], parts, g @ W['O'].T, G); gH = gH + self.gate_back('1', t, gx, (gH * f1[:, None]).sum(-1), G)
        uh, uv, hs, vs = t['in']; g = gH.reshape(-1, D); add(G['F'][:D], hs, g); both = gH.sum(1); add(G['F'][D:], vs, both)
        plus(G['nh'], ((g @ W['F'][:D].T).reshape(gH.shape) * uh).sum(0)); plus(G['ne'], ((both @ W['F'][D:].T) * uv).sum(0))

    def experts(self, rate, near):
        """Steps of the experts, from all rows that asked them."""
        for (k, e), l in self.wait.items():
            X, Y = (np.concatenate([z[i] for z in l]) if len(l) > 1 else l[0][i] for i in (0, 1)); q = self.see(k, X, Y); C, big = (self.M[e], self.size[0][e]) if k == 'M' else (self.D[e], self.size[1][e]); add(C, X / q[0], Y / q[1], -rate * big / near)
        self.wait = collections.defaultdict(list)

    def see(self, k, X, Y):
        """Usual sizes of the inputs and gradients of the experts, all experts together."""
        s = self.__dict__.setdefault('seen', {}); x, y = (X * X).mean(0), (Y * Y).mean(0)
        if k not in s: s[k] = [x.copy(), y.copy(), 1]
        a = s[k]; n = a[2] = min(a[2] + 1, 2000)
        a[0] += (x - a[0]) / n; a[1] += (y - a[1]) / n
        return np.sqrt(a[0] + .1 * a[0].mean()), np.sqrt(a[1] + .1 * a[1].mean())

    def zero(self): return {k: np.zeros_like(v) for k, v in self.W.items()}


G_ = 2


class Adam:
    def __init__(self, W, size): self.m, self.v, self.n, self.size = {k: np.zeros_like(x) for k, x in W.items()}, {k: np.zeros_like(x) for k, x in W.items()}, 0, size

    def __call__(self, W, G, rate, b1=.9, b2=.99):
        self.n += 1; c1, c2 = 1 - b1 ** self.n, 1 - b2 ** self.n
        for k, g in G.items():
            m, v = self.m[k], self.v[k]; m += (1 - b1) * (g - m); v += (1 - b2) * (g * g - v); W[k] -= (rate * self.size[k] / c1) * m / (np.sqrt(v / c2) + 1e-12)
