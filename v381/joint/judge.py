"""judge.py FILE LAYER...: errors of the light experts of a layer of this file on the test texts: of the sum of the experts, row by row"""
from lib5 import *
file = sys.argv[1]; f = Exact(); info = np.load(S + '/t/compact/in3/first.npz'); n = int(info['n']); group = np.full(n, 'start ', 'U6'); ends = np.append(info['first'], n)
for i, k in enumerate(info['names']): group[ends[i] + info['begin'][i]:ends[i + 1]] = 'answer' if k[:2] == 'a-' else 'chat'
m = library().zd_open; m.restype = ctypes.c_void_p; H1 = m(file.encode(), 1, 0, ctypes.c_int64(int(1.5e9))); assert H1; F1 = os.open(file, os.O_RDONLY); entry = np.frombuffer(os.pread(F1, 16 * L * E, f.more[8]), f.entry.dtype)
def light(l, e):
    x = entry[l * E + e]; b = np.frombuffer(os.pread(F1, int(x['bytes']), int(x['at']) & (1 << 43) - PAGE), 'u1'); u = b[:16].view('<f4'); at = b[16 + 2 * H:16 + 2 * H + 4 * 270].view('<u4').astype('i8') * 16; out = []
    if u[0] < 0: return None
    for i, (first, count, k) in enumerate(((0, 180, D), (180, 90, H))):
        q = np.empty((count, k // 4, 32, 4), '<i2'); assert library().zd_unfold(ctypes.c_void_p(H1), l, 4 + 2 * e + i, P(q)) == 0; s = np.stack([b[a - 128:a].view('<f2') for a in at[first:first + count]]).astype('d')
        out.append(((q.transpose(1, 3, 0, 2).reshape(k, count * 32) * (s[:, :32].ravel() * u[i])).astype('f'), (s[:, 32:].ravel() * u[2 + i]).astype('f')))
    return out
if __name__ == '__main__':
    for l in map(int, sys.argv[2:]):
        I = Inputs(l, [S + '/t/compact/in3/']); Y, Z, T = np.zeros((n, D), 'f'), np.zeros((n, D), 'f'), np.zeros((n, D), 'f'); X = I.rows(np.arange(n)); own = []
        for e in range(E):
            r, s = I.of(e); (A, ab), (B, bb) = f(l, e); (A2, _), (B2, b2) = light(l, e); y, z = hidden(X[r] @ A + ab) @ B, hidden(X[r] @ A2 + ab) @ B2; assert np.abs(b2 - bb).max() < 1e-3 * np.abs(bb).max() + 1e-9
            s = s[:, None]; Y[r] += s * (y + bb); Z[r] += s * (z + bb); T[r] += s * (hidden(X[r] @ A2 + ab) @ B); g = group[r] == 'answer'
            if g.sum() > 20: d = (z - y)[g]; own.append((e, g.mean() * len(r) / n, np.sqrt((d**2).sum() / (y[g]**2).sum()), float((z[g] * y[g]).sum() / (y[g]**2).sum()), np.sqrt((d.mean(0)**2).sum() / (d**2).sum(1).mean())))
        R = Z - Y; print(f'layer {l}:', '; '.join(f'{k.strip()}: together {np.sqrt((R[g]**2).sum() / (Y[g]**2).sum()):.3f}, by row mean {np.sqrt(((R[g]**2).sum(1) / (Y[g]**2).sum(1)).mean()):.3f}, median {np.median(np.sqrt((R[g]**2).sum(1) / (Y[g]**2).sum(1))):.3f}, 99% {np.quantile(np.sqrt((R[g]**2).sum(1) / (Y[g]**2).sum(1)), .99):.3f}, slope {(Z[g] * Y[g]).sum() / (Y[g]**2).sum():.3f}, mean error {np.sqrt((R[g].mean(0)**2).sum() / (R[g]**2).sum(1).mean()):.3f}' for k, g in ((k, group == k) for k in ('start ', 'chat', 'answer'))))
        g = group == 'answer'; v = (R[g]**2).mean(0); w = (Y[g]**2).mean(0); o = np.argsort(-w); print('   dimensions: the 10 largest have', f'{w[o[:10]].sum() / w.sum():.3f} of the results and {v[o[:10]].sum() / v.sum():.3f} of the errors; the 100 largest {w[o[:100]].sum() / w.sum():.3f} and {v[o[:100]].sum() / v.sum():.3f}'); size = np.sqrt((Y[g]**2).sum(1)); print('   size of the rows: quantiles', np.quantile(size, [0, .1, .5, .9, .99, 1]).round(1))
        q = np.linalg.svd(R[g][::3], compute_uv=False)**2; print('   part of the errors in the 1, 10, 100 largest directions', (np.cumsum(q) / q.sum())[[0, 9, 99]].round(3)); print('   experts (number, use, error, slope, constant part):', ' '.join(f'{e}:{u:.2f}/{x:.2f}/{s:.2f}/{c:.2f}' for e, u, x, s, c in sorted(own, key=lambda t: -t[1])[:14]), flush=True)
