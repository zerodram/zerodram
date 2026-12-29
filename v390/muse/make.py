"""A file with layers of the real shape of Muse Glimmer 1.5 and random numbers with about 2.5 bits, for measuring how long a pass takes.
make.py OUT.zdram [LAYERS]"""
import sys
sys.path[:0] = ['tests', 'python']
import numpy as np
import synthetic
from zerodram.large import CLOSED, GATED, ready, speeds, write_large

out, L = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 4
D, H, G, HD, M, V = 6656, 32, 2, 128, 19968, 1024
rng = np.random.default_rng(1)
noise = lambda *s: rng.normal(size=s).astype('f')
half = lambda x: np.asarray(x, 'f2').astype('f')
vector = lambda *s: half(np.exp(.2 * noise(*s)))
small = lambda n: half(.1 * noise(n))


def base(k=1024, n=1024):
    width = rng.choice([0, 3, 4], (k // 4, n // 32), p=[.04, .5, .46])
    full = lambda a: np.repeat(np.repeat(a, 4, 0), 32, 1)
    b = full(width)
    y = np.floor((rng.random((k, n)) - .5) * 2.**b).astype('i4')
    x = synthetic.ruled(y.reshape(k, n // 32, 32)[:, :, synthetic.PATH])
    # the rule can move a number out of its range: put it back without changing the lowest two bits
    lim = 2**np.maximum(b.reshape(k, n // 32, 32)[:, :, synthetic.PATH] - 1, 0)
    x = np.where(lim < 2, 0, (x + lim) % (2 * np.maximum(lim, 1)) - lim)
    y = np.empty((k, n // 32, 32), 'i4')
    y[:, :, synthetic.PATH] = x
    y = y.reshape(k, n)
    three = (rng.random(width.shape) < .4)
    w = np.where(b > 0, (2 + full(three)) * (2 * y + 1), 0).astype('i2')
    return w, np.where(width > 0, width | three << 4, 0).astype('u1')


W, K = base()
print('bits stored', np.maximum(K & 15, 1).astype(float).mean() - 1)


def matrix(k, n, size):
    a, b = -(-k // 1024), -(-n // 1024)
    w, kind = np.tile(W, (a, b))[:k, :n], np.tile(K, (a, b))[:k // 4, :n // 32]
    length = np.sqrt((W.astype('d')**2).sum(0).mean() * k / 1024)
    return w, kind, half(size * .3 * np.exp(.3 * noise(n)) / length), half(.1 * noise(n))


layer = ready(dict(m=[matrix(D, (2 * H + 2 * G) * HD, 2), matrix(H * HD, D, 1), matrix(D, 2 * M, 2), matrix(M, D, 1)], n1=vector(D), z1=small(D), n2=vector(D), z2=small(D),
                   ao=vector(H * HD), zo=small(H * HD), nq=vector(G, HD), nk=vector(G, HD), zd=small(M), c1=vector(D), c2=vector(D), cache=rng.integers(5, 9, (G, 4, 16))))
w, kind = np.tile(W, (7, 1))[:D], np.tile(K, (7, 1))[:D // 4]
table = w, kind, half(np.exp(.3 * noise(V)) / np.sqrt((w.astype('d')**2).sum(0))), rng.permutation(V)
m = dict(kv=G, heads=H, head=HD, hidden=M, speed=speeds(5e5, HD), eps=1e-5, ways=GATED | CLOSED, window=2048, muse=dict(least=1e-8, cap=20., free=4), top=0, count=0,
         norm=np.exp(.2 * noise(D)), input=np.exp(.2 * noise(D)), table=table, first=table, layers=[layer] * L)
n = write_large(out, m, (), 131072)
print(out, n / 1e6, 'MB;', L, 'layers')
