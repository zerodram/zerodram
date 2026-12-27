"""Makes the file of the predictor: every matrix is fitted to what the original does and rounded, one after the other."""
import os, sys, time, pickle, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/pred', S + '/t/zl4', S + '/big/next/python']
from stats import *; from data import *
import ours

LAM = .5


def moments(x, y, w=None):
    """Weighted second moments about the means: inputs, inputs times targets, means, how many rows these are worth."""
    w = np.ones(len(x), 'f4') if w is None else w.astype('f4')
    s = max(float(w.sum()), 1e-30)
    mx, my = w @ x / s, w @ y / s
    r = np.sqrt(w)[:, None]
    a, b = (x - mx) * r, (y - my) * r
    return a.T @ a / s, a.T @ b / s, mx, my, s * s / max(float((w * w).sum()), 1e-30)


def factor(C, damp):
    """Upper U with U'U = inv(C + damp*diag(C)), and the sizes of the inputs."""
    d = C.diagonal()
    s = np.sqrt(np.maximum(d, 1e-5 * d.mean() + 1e-20)).astype('f4')
    C = C / s / s[:, None]
    C[np.arange(len(C)), np.arange(len(C))] += damp
    try:
        L = np.linalg.cholesky(C[::-1, ::-1].astype('f4'))
        if not np.isfinite(L).all():
            raise np.linalg.LinAlgError
    except np.linalg.LinAlgError:
        L = np.linalg.cholesky(C[::-1, ::-1].astype('d') + damp * np.eye(len(C)))
    return np.linalg.inv(L).astype('f4')[::-1, ::-1] / s, s


def fit(xx, xy, W0, damp, pull):
    """Least squares towards the targets, with a pull to W0. Returns W, and U for the rounding."""
    U, s = factor(xx, pull)
    W = U.T @ (U @ (xy + pull * (s * s)[:, None] * W0))
    return W.astype('f4'), U if damp == pull else factor(xx, damp)[0]


def codes(x):
    """Inputs as the engine takes them: whole numbers from -255 to 255 with one unit per row."""
    low, high = np.minimum(x.min(1, keepdims=True), 0), np.maximum(x.max(1, keepdims=True), 0)
    unit = (high - low) / 255 + 1e-30
    zero = np.rint(-low / unit)
    return (np.clip(np.rint(x / unit) + zero, 0, 255) - zero) * unit


class Matrix:
    """Weights q/4 * a[input] * c[output], plus b."""

    def __init__(self, W, U, a, c, fixed=False):
        large = np.abs(W)
        if fixed:
            c = np.maximum(c, (large / a[:, None]).max(0) / 3800)
        else:
            a = np.maximum(a, (large / c).max(1) / 3800)
        a, c = a.astype('f4').copy(), c.astype('f4').copy()
        for _ in range(12):
            q, kind = ours.rounded(W, U, a, c, LAM)
            long = np.abs(q.astype('i4')).sum(0) >= 2**31 // 255
            bad = not ours.valid(q, kind)
            if not bad and not long.any():
                break
            if bad:
                (c if fixed else a)[:] *= 2
            else:
                c[long] *= 2
        else:
            raise ArithmeticError('a matrix cannot be rounded')
        self.q, self.kind, self.a, self.c = q, kind, a, c
        self.bytes = ours.size(kind, *W.shape)

    def center(self, x, y, zero=None):
        """x, y: means of the inputs and of the targets. zero: what is taken away from the inputs."""
        self.zero = x if zero is None else zero
        self.b = y - (x - self.zero) @ self.w()
        return self

    def w(self):
        return self.q * (.25 * self.a)[:, None] * self.c

    def __call__(self, x):
        y = codes((x - self.zero) * self.a) @ (self.q * (.25 * self.c)) + self.b
        return y.astype('f4')

    def parts(self, unit=1.):
        return self.q, self.kind, .25 * self.c * unit, self.b * unit


def convert(o, texts, tests, s, n, head, often, kappa):
    start, N, step = time.time(), s['N'], o['step']
    log = lambda *x: print(f'{time.time() - start:6.1f} s ', *x, flush=True)
    way = lambda imp: .5 / np.sqrt(imp)
    mean = lambda k: s[k] / N
    used, out = {}, {}
    count = lambda name, m: used.__setitem__(name, used.get(name, 0) + m.bytes)
    # an order of the hidden units that brings small numbers together
    sizes = spread(mean('z2'), mean('u2'))
    hid = s['hid'] / np.maximum(s['uses'], 1)[:, None]
    n.hidden = np.tile(np.arange(HIDDEN), (E, 1))
    orders = []
    for e in range(E):
        m = n.m(e) * np.sqrt(fisher(s['gm'][e])) * sizes
        d = n.d(e) * np.sqrt(fisher(s['gd'][e])) * np.sqrt(hid[e])[:, None]
        orders.append(nest(level(m, 0).reshape(-1, 2, 16).sum(1).ravel(), level(d, 1), 16))
    back_ = np.argsort(pairs(np.arange(HIDDEN)))
    n.hidden = np.stack(orders)
    gm = np.stack([s['gm'][e][back_[pairs(n.hidden[e])]] for e in range(E)])
    hid = np.take_along_axis(hid, n.hidden, 1)
    log('orders')

    H, V, ends = np.concatenate([t[0] for t in texts + tests]), np.concatenate([t[1] for t in texts + tests]), np.cumsum([0] + [len(t[0]) for t in texts + tests])
    Nt, N_ = ends[len(texts)], len(H)
    parts, f = [slice(a, b) for a, b in zip(ends[:-1], ends[1:])], lambda x: np.asarray(x, 'f4')
    train = parts[:len(texts)]

    def product(name, x, y, W0, imp, pull=None, same=False, dense=o['dense'], w=None):
        """Fits and rounds a matrix [inputs, outputs]. same: all inputs have one scale, and nothing is taken away from them."""
        xx, xy, mx, my, _ = moments(x, y, w)
        imp = imp.astype('f4')
        big = ((xx @ W0) * W0).sum(0)
        gone = imp <= 0
        if gone.any():  # outputs that short texts do not use: the same relative error as the others
            imp = np.where(gone, np.median((imp * big)[~gone]) / np.maximum(big, 1e-6 * big.max()), imp)
        W, U = fit(xx, xy, W0, o['damp'], pull or o['damp'])
        a = dense * step * U.diagonal()
        if same:
            a = np.full_like(a, np.exp(np.log(a).mean()))
        m = Matrix(W, U, a, way(imp), same).center(mx, my, np.zeros_like(mx) if same else None)
        count(name, m)
        return m

    def seen(g):
        used_ = g > 0
        return np.where(used_, g + .1 * g[used_].mean(), 0)

    def gate(g, k, X, Y):
        """Rounds a gate. Returns its two matrices, the inputs of what follows and the shares, student and teacher."""
        fs, ft = g.flat(Y), g.flat(X)
        yt = ft @ g.down
        fd = product('gate', fs[:Nt], yt[:Nt], g.down, seen(mean('down' + k)))
        ys = fd(fs)
        ins, int_ = silu(ys[:, :RANK]), silu(yt[:, :RANK])
        ut = int_ @ g.up
        fu = product('gate', ins[:Nt], ut[:Nt], g.up, fisher(mean('up' + k)), same=True)
        us = fu(ins)
        return fd, fu, g.join(fs, us), g.join(ft, ut), g.ask(ys) if g.shares else None, g.ask(yt) if g.shares else None

    f = lambda x: np.asarray(x, 'f4')

    def front(g, k, fd, fu, a, zero):
        q, kind, c, b = fu.parts()
        out.update({'down' + k: fd.parts(), 'up' + k: (q, kind, c * fu.a[0], b), 'n' + k: f(g.n * fd.a), 'z' + k: f(fd.zero * fd.a),
                    'w' + k: f((g.n.reshape(B, -1) / B * a).ravel())} | ({} if zero is None else {'s' + k: f(zero * a)}))

    # the states and the vector of the next token
    x, v = (unit(H) * n.nh).reshape(-1, D), unit(V) * n.ne
    X = (x @ n.F[:D]).reshape(-1, B, D) + (v @ n.F[D:])[:, None]
    imp = mean('front')
    ff = [product('front', p[:q], p[:q] @ F, F, fisher(i)) for p, q, F, i in ((x, Nt * B, n.F[:D], imp / B), (v, Nt, n.F[D:], mean('both')))]
    Y = ff[0](x).reshape(-1, B, D) + ff[1](v)[:, None]
    out.update(front=[p.parts() for p in ff], nh=f(n.nh.ravel() * np.tile(ff[0].a, B)), zh=f(ff[0].zero * ff[0].a), ne=f(n.ne * ff[1].a), ze=f(ff[1].zero * ff[1].a))
    del x, v, H, V
    error = lambda: f'error of the state {np.sqrt(((Y - X)[Nt:]**2).sum() / (X[Nt:]**2).sum()):.4f}'
    log(f'front {used["front"] / 1e6:.2f} MB,', error())
    fd, fu, xs, xt, ws, wt = gate(n.first, '1', X, Y)
    log('first gate')
    at = xt @ n.A
    fa = product('attention', xs[:Nt], at[:Nt], n.A, seen(np.append(mean('ga'), np.zeros(n.A.shape[1] - len(s['ga'])))))
    as_ = fa(xs)
    ot, os_ = (np.concatenate([n.attention(y[t]) for t in parts]) for y in (at, as_))
    X = X + (ot @ n.O)[:, None] * wt[..., None]
    p = (ws**2).sum(1)
    left = np.einsum('nb,nbd->nd', ws, X - Y) / (p + 1e-3 * p.mean())[:, None]
    big = (X**2).mean((1, 2))
    fx = product('attention', os_[:Nt], left[:Nt], n.O, fisher(mean('gx')), o['pull'], w=(p / p.mean() * (big.mean() / big))[:Nt])
    Y = Y + fx(os_)[:, None] * ws[..., None]
    front(n.first, '1', fd, fu, fa.a, fa.zero)
    out.update(main=fa.parts(), out=fx.parts(), ao=f(fx.a), zo=f(fx.zero * fx.a), nq=np.tile(n.qn, (G, 1)), nk=np.tile(n.kn, (G, 1)), iq=n.iq, ik=n.ik)
    log('attention', error())
    del at, as_, ot, os_, left, xs, xt
    fd, fu, zs, zt, ws, wt = gate(n.second, '2', X, Y)
    # routes
    base, xy, mz, my, _ = moments(zs[:Nt], zt[:Nt] @ n.R)
    W, U = fit(base, xy, n.R, o['damp'], o['damp'])
    common = step * U.diagonal()
    imp = mean('gr')
    fr = Matrix(W, U, common, o['router'] * way(fisher(imp)).astype('f4'), True).center(mz, my)
    count('router', fr)
    is_, ss = n.route(fr(zs), o['share'])
    it, st = n.route(zt @ n.R)
    rs, rt = groups(is_), groups(it)
    same = np.mean([len(set(a[:TOP]) & set(b[:TOP])) / TOP for a, b in zip(is_[Nt:], it[Nt:])])
    log(f'router {fr.bytes / 1e6:.2f} MB, the same experts {same:.3f}, {(ss[Nt:, :TOP] > 0).sum(1).mean():.2f} of them')
    uses = np.array([(r < Nt).sum() for r, _ in rs], 'f4')
    # importance of the columns: given that the expert is used, times how often that is
    ns, power = s['uses'], s['power']
    x = gm[:-1].reshape(E - 1, -1, 2, 16)
    typical = np.broadcast_to((x.sum((0, 1, 3)) / ns[:-1].sum() / HIDDEN)[None, :, None], (HIDDEN // 16, 2, 16)).ravel()
    usual = np.maximum(uses / Nt, 1 / Nt)
    cm = way(fisher((gm + 64 * typical) / (ns[:, None] + 64)) * usual[:, None])
    per = np.where(ns > 0, power / np.maximum(ns, 1), power[:-1].sum() / ns[:-1].sum())
    cd = way(fisher(s['gd'][:-1].sum(0) / power[:-1].sum()) * (per * usual)[:, None])
    cd[-1] = way(fisher(s['gd'][-1] / ns[-1]))
    cm[-1], cd[-1] = o['dense'] * cm[-1], o['dense'] * cd[-1]
    force = (ws**2).sum(1)
    big = (X**2).mean((1, 2))
    near = force / big * (Nt / (force / big)[:Nt].sum())
    got, ft, fine = np.zeros_like(zs), np.zeros_like(zs), []
    blobs, per_expert = [None] * E, np.zeros(E)
    for e in [E - 1] + list(range(E - 1)):
        M, W0 = n.m(e), n.d(e)
        (r, c), (r2, c2) = rs[e], rt[e]
        g = ss[r, c]
        yt = zt[r] @ M
        t = (r < Nt) & (g > 0)
        prior = o['prior']
        if t.sum() > 1:
            a, b, mu, my, ne = moments(zs[r[t]], yt[t], g[t]**2 * near[r[t]])
        else:
            a, b, mu, my, ne = 0 * base, 0 * base @ M, mz, mz @ M, 0.
        W, U = fit((ne * a + prior * base) / (ne + prior), (ne * b + prior * base @ M) / (ne + prior), M, o['damp'], o['damp'])
        fm = Matrix(W, U, common, cm[e].astype('f4'), True).center(mu, my, mz)
        v, vt = gated(fm(zs[r])), gated(yt)
        want = vt @ W0
        if t.sum() > 1:
            a, b, mu, my, ne = moments(v[t], want[t], g[t]**2 * near[r[t]])
        else:
            mu = np.zeros(HIDDEN, 'f4')
            a, b, my, ne = np.diag(mu), np.zeros((HIDDEN, D), 'f4'), mu @ W0, 0.
        dia = np.diag(hid[e] + 1e-12)
        prior /= 4
        W, U = fit((ne * a + prior * dia) / (ne + prior), (ne * b + prior * dia @ W0) / (ne + prior), W0, o['damp'], o['pull'])
        fw = Matrix(W, U, step * U.diagonal(), cd[e].astype('f4')).center(mu, my)
        got[r] += fw(v) * g[:, None]
        g2 = st[r2, c2]
        ft[r2] += gated(zt[r2] @ M) @ W0 * g2[:, None]
        up = np.ones((HIDDEN // 16, 2, 16), 'f4')
        up[:, 1] = fw.a.reshape(-1, 16)
        blobs[e] = fm.parts(up.ravel()), fw.parts(), f(fw.zero * fw.a)
        per_expert[e] = fm.bytes + fw.bytes
        if e % 64 == 0:
            log(f'expert {e}: {per_expert[per_expert > 0].mean() / 1e6:.3f} MB each')
    used['experts'], used['shared'] = per_expert[:-1].sum(), per_expert[-1]
    X = X + ft[:, None] * wt[..., None]
    Y = Y + got[:, None] * ws[..., None]
    front(n.second, '2', fd, fu, common, mz)
    out.update(router=fr.parts(), often=f(ns / N), experts=blobs)
    log('experts', error())
    fd, fu, ys, yt, _, _ = gate(n.last, '0', X, Y)
    # the table of words
    ys, yt = ys * kappa, yt * kappa
    C = (ys[:Nt].T @ ys[:Nt] / Nt).astype('f4')
    imp = (s['p'] / N + .2 * often + o['floor']).astype('f4')
    U = factor(C, o['damp'])[0]
    d = U.diagonal()
    order = np.argsort(((head / d)**2).sum(1) * imp, kind='stable')
    c = (.5 / np.sqrt(imp))[order]
    W = head[order].T.copy()
    c = np.maximum(c, (np.abs(W) / (o['table'] * d)[:, None]).sum(0) * (4 * 255 / 2**31 / .95))
    a = np.maximum(o['table'] * d, (np.abs(W) / c).max(1) / 3800)
    tm = Matrix(W, U, a, c)
    count('table', tm)
    front(n.last, '0', fd, fu, kappa * tm.a, None)
    out.update(table=(tm.q, tm.kind, .25 * tm.c, order))
    log('table', ' '.join(f'{k} {v / 1e6:.1f}' for k, v in used.items()), f'MB, together {sum(used.values()) / 1e6:.1f}')
    small = np.empty_like(head)
    small[order] = tm.w().T
    # how often are the guesses right?
    result = []
    for (h_, v_, k, P), t in zip(tests, parts[len(texts):]):
        ids = o['ids']
        want = k[2:]
        r = np.arange(len(want)) + 2 >= P + 1
        for y, table in ((yt[t], head), (ys[t], head), (ys[t], small)):
            result.append(np.mean((ids[(y @ table.T).argmax(1)][:len(want)] == want)[r]))
    x = np.array(result).reshape(-1, 3)
    log('right: original, all but the table, all:', np.round(x.mean(0), 4), np.round(x[:, 2], 3))
    return out


if __name__ == '__main__':
    o = dict(step=1e-4, dense=1., damp=.1, pull=.3, prior=1024, router=.125, table=1e-4, floor=2e-6, share=.07) | {k: float(v) for k, v in (x.split('=') for x in sys.argv[2:])}
    order = np.load(S + '/t/mtpq/order.npy'); n = Net(Files(S + '/t/mtp/mtp.bin'), order)
    w = np.fromfile(S + '/t/mtpq/w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile(S + '/t/mtpq/norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D)[:, order]; kappa = (w / n0).mean(0) * 4
    os.chdir(S + '/t/pred'); s = np.load('stats-0.npz'); s = {k: s[k] for k in s.files}; o['ids'] = np.load('ids.npy')
    out = convert(o, [text(*t) for t in CAL], [text(*t) for t in ANSWERS], s, n, np.load('head.npy').astype('f4'), np.load('often.npy'), kappa.astype('f4'))
    pickle.dump(out | dict(ids=o['ids'], options={k: v for k, v in o.items() if k != 'ids'}), open(sys.argv[1], 'wb'), 4)
