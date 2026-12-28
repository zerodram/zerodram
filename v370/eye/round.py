"""round.py C OUT: rounds the matrices one after the other, so that the later inputs make up for the errors of the earlier ones."""
import sys, os, glob, pickle, time; sys.path.insert(0, os.environ['S'] + '/t/eye/work'); from grad import *
import scipy.linalg as sl
W = os.environ['S'] + '/t/eye/'; c0, out = float(sys.argv[1]), sys.argv[2]
def calibration():
    f = W + 'work/calib.pickle'
    if os.path.exists(f): return pickle.load(open(f, 'rb'))
    rng = np.random.default_rng(5); o = []; paths = sorted(p for p in glob.glob('/Library/User Pictures/*/*.heic') if not any(k in p for k in ('Parrot', 'Violin'))) + [W + p for p in ('text/log.png', 'text/menu.png', 'pics/chart.png', 'pics/molecule.png', 'text/letter.png')]
    for p in paths:
        a = look.bmp(p); h, w = a.shape[:2]
        if 'User' in p: k = rng.uniform(.55, 1); a = a[:int(h * k)] if rng.random() < .5 else a[:, :int(w * k)]
        area = int(rng.integers(80, 257)); x, cs, sn, r, c = start(a, most=area * 1024, least=min(area * 1024, 65536)); o.append((x, cs, sn, r, c))
    pickle.dump(o, open(f, 'wb')); return o
def bits(q): n = np.bincount((q - q.min()).ravel()); p = n[n > 0] / q.size; return -(p * np.log2(p)).sum()
def careful(w, C, damp=.01, block=96):  # w [K][N] in steps, C the second moments of the inputs in the same units
    K = len(C); C = C.astype('f8'); C[np.diag_indices(K)] += damp * np.trace(C) / K; U = sl.cholesky(np.linalg.inv(C), lower=False).astype('f4'); w = w.copy(); q = np.empty(w.shape, np.int32)
    for b in range(0, K, block):
        e = min(K, b + block); E = np.empty((e - b, w.shape[1]), 'f4')
        for i in range(b, e): q[i] = np.rint(w[i]); d = (w[i] - q[i]) / U[i, i]; E[i - b] = d; w[i:e] -= U[i, i:e][:, None] * d
        w[e:] -= U[b:e, e:].T @ E
    return q
rms = lambda v: np.maximum(v, .05 * np.sqrt((v ** 2).mean()))
Z = np.load(W + 'work/sens.npz'); result = {}; size = total = 0; t0 = time.time()
def fix(name, X, w):  # X: all inputs, w [K][N]
    global size, total
    gram = sum((x.T @ x).astype('f8') for x in X) / sum(len(x) for x in X); a = rms(np.sqrt(np.diag(gram))).astype('f4'); g = rms(Z[name + '|out']).astype('f4'); f = a[:, None] * g[None] / c0; q = careful(w * f, (gram / np.outer(a, a)).astype('f4'))
    result[name] = (q.astype(np.int16), (c0 / a).astype('f4'), (1 / g).astype('f4')); b = bits(q); size += b * q.size; total += q.size; return q / f
if __name__ == '__main__':
    P = calibration(); xs = [p[0] for p in P]; print(len(P), 'pictures,', sum(len(x) for x in xs), 'patches', flush=True)
    for l in range(27):
        b = f'blocks.{l}.'; G = lambda k: T(b + k); nn = lambda x, k: norm(x)[0] * G(k + '.weight') + G(k + '.bias')
        y = [nn(x, 'norm1') for x in xs]; w = fix(b + 'attn.qkv', y, T(b + 'attn.qkv.weight').T); hs = []
        for i, (_, cs, sn, r, c) in enumerate(P):
            z = y[i] @ w + G('attn.qkv.bias'); q, k, v = (heads(z[:, j * D:(j + 1) * D]) for j in range(3)); q, k = turn(q, cs, sn), turn(k, cs, sn); a = q @ k.transpose(0, 2, 1) / math.sqrt(U); a -= a.max(-1, keepdims=True); np.exp(a, a); a /= a.sum(-1, keepdims=True); hs.append(joined(a @ v))
        w = fix(b + 'attn.proj', hs, T(b + 'attn.proj.weight').T); xs = [x + h @ w + G('attn.proj.bias') for x, h in zip(xs, hs)]; y = [nn(x, 'norm2') for x in xs]
        w = fix(b + 'mlp.linear_fc1', y, T(b + 'mlp.linear_fc1.weight').T); u = [vit.gelu_tanh(v @ w + G('mlp.linear_fc1.bias')) for v in y]; w = fix(b + 'mlp.linear_fc2', u, T(b + 'mlp.linear_fc2.weight').T); xs = [x + v @ w + G('mlp.linear_fc2.bias') for x, v in zip(xs, u)]
        for k in ('attn.qkv', 'attn.proj', 'mlp.linear_fc1', 'mlp.linear_fc2'): vit._p.pop(b + k + '.weight', None)
        if l % 6 == 0: print(l, f'{size / total:.2f} bits, {time.time() - t0:.0f} s', flush=True)
    y = [(norm(x)[0] * T('merger.norm.weight') + T('merger.norm.bias')).reshape(-1, 4608) for x in xs]; w = fix('merger.linear_fc1', y, T('merger.linear_fc1.weight').T); u = [vit.gelu(v @ w + T('merger.linear_fc1.bias')) for v in y]; fix('merger.linear_fc2', u, T('merger.linear_fc2.weight').T)
    print(f'{size / total:.2f} bits, {size / 8e6:.0f} MB, {time.time() - t0:.0f} s'); pickle.dump(result, open(out, 'wb'))
