"""need.py LAYER...: how much errors in every dimension of the state matter for the next layers, and what other step sizes for the last matrix would bring"""
from lib5 import *
f = Exact(); layer = f.h[23]; size_l = struct.calcsize(LAYER)
def vectors(l):
    front = struct.unpack_from('<q', os.pread(f.a, size_l, layer + l * size_l), 64)[0]; v = np.frombuffer(os.pread(f.a, 2 * 4 * D, front), '<f2').astype('f').reshape(4, D); return v  # n1 z1 n2 z2
def gain(l, count=5):
    """of the inputs of the experts of layer l"""
    v = vectors(l); I = Inputs(l); n = len(I.c); use = np.array([(I.p == e).mean() * 4 for e in range(E)]); g = np.zeros(D); rng = np.random.default_rng(l)
    for e in np.argsort(-use)[:count]:
        (A, ab), (B, bb) = f(l, e); r, s = I.of(e); r = rng.choice(r, min(1500, len(r)), False); X = I.rows(r); y = X @ A; var = y.var(0); h = hidden(y + ab); sl = np.minimum(y[:, GATE] + ab[GATE], 7); need = np.zeros(2 * H); s0 = 1 / (1 + np.exp(-1.702 * sl)); u1 = np.clip(y[:, UP] + ab[UP], -7, 7) + 1
        nb = (B.astype('d')**2).sum(1); need[GATE] = (((s0 + 1.702 * sl * s0 * (1 - s0)) * u1)**2).mean(0) * nb; need[UP] = ((sl * s0)**2).mean(0) * nb  # how much a change of a column changes the result
        g += use[e] * ((A.astype('d')**2) * need).sum(1) / ((h @ B)**2).sum(1).mean()
    return g * v[2].astype('d')**2, v
if __name__ == '__main__':
    for l in map(int, sys.argv[1:]):
        w, v = gain(l + 1); (A, ab), (B, bb) = f(l, int(np.argmax(f.entry['at'].reshape(L, E)[l] & PAGE - 1))); b = (B.astype('d')**2).mean(0); r = w * b; k = np.log(r); print(f'layer {l}: need of the dimensions, quantiles relative to the median', np.quantile(w / np.median(w), [0, .01, .1, .5, .9, .99, 1]).round(3), '; columns of B', np.quantile(b / np.median(b), [0, .01, .1, .5, .9, .99, 1]).round(3), f'; both together: mean/geometric mean {r.mean() / np.exp(k.mean()):.2f}, spread {k.std():.2f}, correlation of the logarithms {np.corrcoef(np.log(w), np.log(b))[0, 1]:.2f}')
