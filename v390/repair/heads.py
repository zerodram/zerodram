"""What differs between the parts of two files of gpt-oss that every word needs"""
import os, struct, sys, numpy as np
S = os.environ['S']; sys.path.insert(0, S + '/big/joint/python')
from zerodram.convert import HEADER, FIRST, LAYER
from zerodram.large import MORE
def show(p):
    f = open(p, 'rb'); top = f.read(FIRST); return f, struct.unpack_from(HEADER, top), struct.unpack_from('<' + MORE, top, struct.calcsize(HEADER))
A, B = (show(p) for p in sys.argv[1:3]); D, H, G, V = 2880, 64, 8, 64; W = H * V
def layer(x, i):
    f, h, m = x; at = h[23]; n = struct.calcsize(LAYER); f.seek(at + i * n); r = struct.unpack(LAYER, f.read(n)); f.seek(r[12]); v = np.frombuffer(f.read((4 * D + 2 * W + H) * 2), '<f2').astype('d'); f.seek(r[13]); c = np.frombuffer(f.read(G * V // 2), 'u1')
    parts = np.split(v, np.cumsum([D, D, D, D, W, W])); return r, dict(zip(('n1', 'z1', 'n2', 'z2', 'ao', 'zo', 'sink'), parts)), c
print('layer at', A[1][23], B[1][23])
for i in (0, 1, 6, 12, 18, 23):
    (ra, a, ca), (rb, b, cb) = layer(A, i), layer(B, i)
    print(i, ' '.join(f'{k} {np.abs(a[k] - b[k]).max() / np.abs(a[k]).max():.3g}' for k in a), '| bits of the conversation', f'{ca.mean():.2f} {cb.mean():.2f}', np.bincount(cb, minlength=9).tolist(), '| sinks', np.round(a['sink'][:3], 2), np.round(b['sink'][:3], 2))
    sizes = [(rb[3 * j] , ra[3 * j]) for j in range(4)]
