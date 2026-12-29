"""A network of the shape of MiniCPM5's predictor with random numbers, for measuring how long a guess takes. net.py MODEL OUT.scout [AFTER ...]"""
import struct, sys, os
S = os.environ['S']; sys.path[:0] = [S + '/big/mini/large', S + '/big/mini/python']
import numpy as np
import flare
model, out = sys.argv[1:3]; after = [int(x) for x in sys.argv[3:]] or [0, 1, 2, 3, 4]
with open(model, 'rb') as f: h = struct.unpack('<8s12qq2f10q2f2i32s', f.read(248))
D, V = h[5], h[9]; H, G, HD, M, L, RANK, GROUP = 32, 2, 128, 8192, 5, 256, D // 4
rng = np.random.default_rng(3); f4 = lambda x: np.asarray(x, '<f4')
near = lambda *s: f4(np.exp(.2 * rng.normal(size=s)))
def product(k, n, size=1.): return [near(k), f4(size * .2 / k**.5 * np.exp(.2 * rng.normal(size=n))), f4(np.zeros(n)), rng.integers(0, 256, k * n // 2, 'u1')]
nothing = lambda n, bias: [f4(np.ones(D)), f4(np.ones(n)), f4(np.full(n, bias)), np.zeros(D * n // 2, 'u1')]
data = [f4(rng.normal(size=D)), rng.permutation(D).astype('<i4'), (5e6**(-np.arange(0, HD, 2) / HD)).astype('<f8'), near(D), np.full(16, -1, '<i4'), np.zeros((16, L * G * 2 * HD), '<f2')]
data += product(len(after) * D, D) + nothing(RANK, 1)
for _ in range(2): data += [f4(np.full(V, .01)), rng.integers(-127, 128, (V, RANK)).astype('i1')]
plain = f4(np.stack([np.ones((2, D)), np.zeros((2, D))], 1))
for l in range(L):
    data += [near(HD), near(HD), near(D), near(D), plain, plain]
    for k, n in (D, 2 * G * HD), (D, (H + 2 * G) * HD), (H * HD, D), (D, 2 * M), (M, D): data += product(k, n, .5)
    data += nothing(16, 0) * 2
more = struct.pack('<4i2fif', HD, GROUP, RANK, V, 1., 1., 1, 1e-6)
flare.save(out, model, data, (D, H, G, M, L, 7), after, 1., flare.SURE, b'ZDFLARE2', more, 2 * flare.PIECE)
print(out, os.path.getsize(out) / 1e6, 'MB')
