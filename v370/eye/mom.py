"""Means and second moments of all inputs in the original, over the calibration: mom/NAME.npz"""
import sys, os; sys.argv = sys.argv[:1] + ['1', 'x']; sys.path.insert(0, os.environ['S'] + '/t/eye/work')
from round import *
O = W + 'work/mom/'; os.makedirs(O, exist_ok=True)
def keep(name, X, w):
    n = sum(len(x) for x in X); m = sum(x.sum(0, dtype='f8') for x in X) / n; C = sum((x.T @ x).astype('f8') for x in X) / n - np.outer(m, m); most = np.max([np.abs(x - m.astype('f4')).max(0) for x in X], 0); Y = [x @ w for x in X]; my = sum(y.sum(0, dtype='f8') for y in Y) / n; vy = sum(((y - my) ** 2).sum(0, dtype='f8') for y in Y) / n
    np.savez(O + name, m=m.astype('f4'), C=C.astype('f4'), most=most.astype('f4'), my=my.astype('f4'), sy=np.sqrt(vy).astype('f4')); return Y
P = calibration(); xs = [p[0] for p in P]; t0 = time.time()
for l in range(27):
    b = f'blocks.{l}.'; G = lambda k: T(b + k); nn = lambda x, k: norm(x)[0] * G(k + '.weight') + G(k + '.bias'); w = {k: T(b + k + '.weight').T for k in ('attn.qkv', 'attn.proj', 'mlp.linear_fc1', 'mlp.linear_fc2')}; Y = keep(b + 'attn.qkv', [nn(x, 'norm1') for x in xs], w['attn.qkv']); H = []
    for z, (_, cs, sn, r, c) in zip(Y, P): z = z + G('attn.qkv.bias'); q, k, v = (heads(z[:, j * D:(j + 1) * D]) for j in range(3)); q, k = turn(q, cs, sn), turn(k, cs, sn); a = q @ k.transpose(0, 2, 1) / math.sqrt(72); a -= a.max(-1, keepdims=True); np.exp(a, a); a /= a.sum(-1, keepdims=True); H.append(joined(a @ v))
    Y = keep(b + 'attn.proj', H, w['attn.proj']); xs = [x + y + G('attn.proj.bias') for x, y in zip(xs, Y)]; Y = keep(b + 'mlp.linear_fc1', [nn(x, 'norm2') for x in xs], w['mlp.linear_fc1']); Y = keep(b + 'mlp.linear_fc2', [vit.gelu_tanh(y + G('mlp.linear_fc1.bias')) for y in Y], w['mlp.linear_fc2']); xs = [x + y + G('mlp.linear_fc2.bias') for x, y in zip(xs, Y)]
    for k in w: vit._p.pop(b + k + '.weight', None)
    if l % 9 == 0: print(l, f'{time.time() - t0:.0f} s', flush=True)
X = [(norm(x)[0] * T('merger.norm.weight') + T('merger.norm.bias')).reshape(-1, 4608) for x in xs]; Y = keep('merger.linear_fc1', X, T('merger.linear_fc1.weight').T); keep('merger.linear_fc2', [vit.gelu(y + T('merger.linear_fc1.bias')) for y in Y], T('merger.linear_fc2.weight').T); X0 = None
print(f'{time.time() - t0:.0f} s')
