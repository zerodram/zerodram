"""pack3.py STEP OUT: rounds all matrices with feedback, columns and hidden units in the order of their size. OUT[name] = q, kind, in, out, bias, to:
y[to[j]] = (x * in) @ q[:, j] * out[j] + bias[j]"""
import os
import sys, time; sys.argv, args = sys.argv[:1] + ['1', 'x'], sys.argv[1:]; W0 = os.environ['S'] + '/t/'; sys.path[:0] = [W0 + 'eye/work', W0 + 'zl4']
from round import *; import ours
KAPPA, step, OUT = .33, float(args[0]), args[1]; size = total = damage = 0; result = {}
def factor(C, damp=.03):
    d = C.diagonal(); s = np.sqrt(np.maximum(d, .01 * d.mean() + 1e-20)); C = (C / s / s[:, None]).astype('d'); C[np.diag_indices(len(C))] += damp; L = np.linalg.cholesky(C[::-1, ::-1]); return (np.linalg.inv(L)[::-1, ::-1] / s).astype('f4')
def pad(a, n, axis=0, **how): p = [(0, 0)] * a.ndim; p[axis] = (0, n); return np.pad(a, p, **how) if n else a
def fix(name, place, rows=False, part=None):  # place: where a result belongs. part: columns that stay together. rows: the inputs may come in any order, returns the place of each
    global size, total, damage
    M = np.load(W + 'work/mom/' + name + '.npz'); w = T(name + '.weight').T.astype('f4'); b0 = T(name + '.bias'); C, m, sy = M['C'].astype('f8'), M['m'].astype('f8'), M['sy']; imp = (Z[name + '|out'] ** 2).astype('f8'); K, N = w.shape; total += K * N
    c = .5 / np.sqrt(np.maximum(imp, 1e-4 * imp.mean())); most = .3 * sy; most = np.minimum(most, .3) if name.endswith('fc1') else most; c = np.minimum(c, most / (step * 2 * KAPPA * math.sqrt(K))); d = C.diagonal(); s = np.sqrt(np.maximum(d, .01 * d.mean())); big = np.abs(m) + M['most'].astype('f8'); P = (w.astype('f8') ** 2) @ imp; Dw = float((imp * (c * step * 2 * KAPPA) ** 2).sum() * K)
    r = np.argsort((((w * s[:, None] / c) ** 2).mean(1))) if rows else np.arange(K); w, m, big, P = w[r], m[r], big[r], P[r]; C = C[r][:, r]; more = -K % 32 if rows else 0; big = np.concatenate([np.full(more, 1e-9), big]); P = np.concatenate([np.zeros(more), P]); w = np.concatenate([np.zeros((more, N), 'f4'), w]); m = np.concatenate([np.zeros(more), m])
    if more: D2 = np.zeros((K + more,) * 2); D2[more:, more:] = C; C = D2
    U = factor(C); A = U.diagonal().astype('f8'); cost = []
    for L in [1e9] + list(np.geomspace(300, 3, 27)): v = np.minimum(A, L / big); cost.append((2 * (v * big).max() ** 2 * (P / v ** 2).sum() / 255 ** 2 / 12 + 2 * math.log(2) * Dw * np.log2(A / v).mean(), L))  # the largest scaled input: small ones make 8 bits fine enough, but cost bits
    L = min(cost)[1]; W1 = np.abs(np.concatenate([np.zeros((more, N), 'f4'), w]) if len(w) < len(A) else w)
    while (4 * ((1 / (step * np.minimum(A, L / big))).astype('f4') @ W1) / c).max() > 7.6e6 and L < 1e5: L *= 1.2  # whole numbers of 32 bits must hold the sums
    a = step * np.minimum(A, L / big); o = np.lexsort((np.sqrt(((w / a[:, None]) ** 2).mean(0)) / c, np.zeros(N) if part is None else part)); w, c, imp, b, to = w[:, o], c[o], imp[o], b0[o], np.asarray(place)[o]; n = -N % 32
    if n: w = pad(w, n, 1); c = pad(c, n, mode='edge'); imp = pad(imp, n); b = pad(b, n); to = np.concatenate([to, np.setdiff1d(np.arange(N + n), to)])
    a = np.maximum(a, (np.abs(w) / c).max(1) / 3800).astype('f4'); c = c.astype('f4'); q, kind = ours.rounded(w, U, a, c, .5); assert ours.valid(q, kind) and np.abs(q.astype('i4')).sum(0).max() < 2 ** 31 // 255
    v = q * (.25 * a)[:, None] * c; E = (v - w).astype('f8'); damage += float((((C @ E) * E).sum(0) * imp).sum()); size += ours.size(kind, *w.shape); result[name] = (q, kind, .25 * a, c, (b - m @ E).astype('f4'), to.astype('u2'))
    if rows: p = np.empty(K, int); p[r] = np.arange(K) + more; return p
if __name__ == '__main__':
    t0 = time.time(); h = np.arange(1152) // 72; part = np.tile(h // 4, 3); line = np.concatenate([i * 288 + h % 4 * 72 + np.arange(1152) % 72 for i in range(3)])
    for l in range(27):
        b = f'blocks.{l}.'; fix(b + 'attn.qkv', line, part=part); fix(b + 'attn.proj', np.arange(1152)); fix(b + 'mlp.linear_fc1', fix(b + 'mlp.linear_fc2', np.arange(1152), True))
        for k in ('attn.qkv', 'attn.proj', 'mlp.linear_fc1', 'mlp.linear_fc2'): vit._p.pop(b + k + '.weight', None)
        if l % 9 == 0: print(l, f'{size * 8 / total:.2f} bits, {time.time() - t0:.0f} s', flush=True)
    order = np.load(W0 + 'mtpq/order.npy'); p = np.empty(2048, int); p[order] = np.arange(2048); fix('merger.linear_fc1', fix('merger.linear_fc2', p, True)); print(f'step {step}: {size * 8 / total:.2f} bits, {size / 1e6:.0f} MB, damage {math.sqrt(damage):.4f}, {time.time() - t0:.0f} s'); pickle.dump(result, open(OUT, 'wb'), protocol=4)
