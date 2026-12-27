import numpy as np
a = np.frombuffer(open('norm.bin', 'rb').read(), 'u2'); n = 1 + (a.astype('u4') << 16).view('f4').reshape(4, -1).astype('f8')
w = np.fromfile('w.f32', 'f4').reshape(4, -1).astype('f8'); print(n.shape, w.shape, n[:, :3], w[:, :3])
D = n.shape[1]
# the same shares of the branches: ratios to the length over the four branches
u, v = n / np.sqrt((n * n).sum(0)), w / np.sqrt((w * w).sum(0))
far = ((v.T[:, None, :] - u.T[None]) ** 2).sum(-1)          # [file, original]
o = far.argmin(1); best = far.min(1); second = np.partition(far, 1, 1)[:, 1]
print('different', len(set(o.tolist())), 'of', D, 'worst', best.max() ** .5, 'nearest other', second.min() ** .5)
k = (w / n[:, o]).mean(0); print('size of w / n:', k.min(), k.max(), 'spread between branches', np.abs(w / n[:, o] / k - 1).max())
np.save('order.npy', o)
