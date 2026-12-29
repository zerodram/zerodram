"""A file with layers of the real shape of MiniCPM5-15B-A2.5B and random numbers (about 2.8 bits in the experts, 4.6 in the rest), for measuring how long
a pass takes. make.py OUT.zdram [LAYERS] [VOCABULARY]. In the folder of the branch mini."""
import sys
sys.path[:0] = ['tests', 'python']
import numpy as np
import synthetic
from zerodram.large import GATED, RAW, SIGMOIDS, expert, ready, speeds, write_large

out, L, V = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 7, int(sys.argv[3]) if len(sys.argv) > 3 else 1024
D, H, G, HD, M, E, TOP = 2048, 32, 2, 128, 512, 160, 16
rng = np.random.default_rng(1)
noise = lambda *s: rng.normal(size=s).astype('f')
half = lambda x: np.asarray(x, 'f2').astype('f')
vector = lambda *s: half(np.exp(.2 * noise(*s)))
small = lambda n: half(.1 * noise(n))


def base(widths, p, k=1024, n=1024):
    width = rng.choice(widths, (k // 4, n // 32), p=p)
    full = lambda a: np.repeat(np.repeat(a, 4, 0), 32, 1)
    b = full(width)
    y = np.floor((rng.random((k, n)) - .5) * 2.**b).astype('i4')
    x = synthetic.ruled(y.reshape(k, n // 32, 32)[:, :, synthetic.PATH])
    lim = 2**np.maximum(b.reshape(k, n // 32, 32)[:, :, synthetic.PATH] - 1, 0)
    x = np.where(lim < 2, 0, (x + lim) % (2 * np.maximum(lim, 1)) - lim)
    y = np.empty((k, n // 32, 32), 'i4')
    y[:, :, synthetic.PATH] = x
    y = y.reshape(k, n)
    three = (rng.random(width.shape) < .4) & (width < 8)
    print('bits stored', (np.maximum(width, 1) - 1).mean())
    return np.where(b > 0, (2 + full(three)) * (2 * y + 1), 0).astype('i2'), np.where(width > 0, width | three << 4, 0).astype('u1')


DENSE, EXPERT = base([4, 5, 6, 7], [.1, .35, .4, .15]), base([0, 3, 4, 5], [.02, .38, .45, .15])


def matrix(k, n, size, of=DENSE):
    W, K = of
    a, b = -(-k // 1024), -(-n // 1024)
    w, kind = np.tile(W, (a, b))[:k, :n], np.tile(K, (a, b))[:k // 4, :n // 32]
    length = np.sqrt((W.astype('d')**2).sum(0).mean() * k / 1024)
    return w, kind, half(size * .3 * np.exp(.3 * noise(n)) / length), half(.1 * noise(n))


layers = [ready(dict(m=[matrix(D, (2 * H + 2 * G) * HD, 2), matrix(H * HD, D, 1), matrix(D, E, 1)], n1=vector(D), z1=small(D), n2=vector(D), z2=small(D), ao=vector(H * HD), zo=small(H * HD),
                     cache=rng.integers(5, 9, (G, 4, 16)), bias=.1 * noise(E))) for _ in range(L)]
some = [expert(matrix(D, 2 * M, 2, EXPERT), matrix(M, D, .3, EXPERT), small(M)) for _ in range(8)]
print('an expert has', len(some[0]) / 1e6, 'MB')
w, kind = np.tile(DENSE[0], (2, -(-V // 1024)))[:D, :V], np.tile(DENSE[1], (2, -(-V // 1024)))[:D // 4, :V // 32]
table = w, kind, half(np.exp(.3 * noise(V)) / np.sqrt((w[:, :1024].astype('d')**2).sum(0).mean())), rng.permutation(V)
m = dict(kv=G, heads=H, head=HD, hidden=M, speed=speeds(5e6, HD), eps=1e-6, ways=RAW | GATED | SIGMOIDS, muse=dict(scale=3.66), top=TOP, count=E, share=0, norm=np.exp(.2 * noise(D)), input=np.exp(.2 * noise(D)),
         table=table, first=table, layers=layers)
n = write_large(out, m, (some[int(i)] for i in rng.integers(0, 8, L * (E + 1))), 131072)
print(out, n / 1e6, 'MB;', L, 'layers')
