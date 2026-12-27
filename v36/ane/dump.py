import numpy as np, sys
f = open(sys.argv[1], 'rb'); n, k, c, _ = np.fromfile(f, 'i4', 4)
x = np.fromfile(f, 'f4', n * k).reshape(n, k).astype('f8'); y = np.fromfile(f, 'f4', n * c).reshape(n, c); z = np.fromfile(f, 'f4', n * c).reshape(n, c)
w = np.fromfile(f, 'f4', c * k).reshape(c, k).astype('f8'); b = np.fromfile(f, 'f4', c)
t = x @ w.T + b
e, g = y - t, z - t
print(n, k, c, 'rms', np.sqrt((t**2).mean()), 'neural', np.sqrt((e**2).sum() / (t**2).sum()), 'processor', np.sqrt((g**2).sum() / (t**2).sum()))
ec = (e**2).sum(0); o = np.argsort(-ec)[:6]; print('columns', [(int(i), round(float(ec[i] / ec.sum()), 3)) for i in o])
er = (e**2).sum(1); o = np.argsort(-er)[:6]; print('rows', [(int(i), round(float(er[i] / er.sum()), 3)) for i in o])
r, d = np.unravel_index(np.argmax(np.abs(e)), e.shape)
print('worst', r, d, 'true', t[r, d], 'neural', y[r, d], 'processor', z[r, d], 'bias', b[d])
print('largest input of the row', np.abs(x[r]).max(), 'rms of the row', np.sqrt((x[r]**2).mean()), 'all', np.abs(x).max())
print('weights of the column: largest', np.abs(w[d]).max(), 'rms', np.sqrt((w[d]**2).mean()), 'all', np.abs(w).max(), 'smallest rms of a column', np.sqrt((w**2).mean(1)).min())
p = x[r] * w[d]; print('largest term', np.abs(p).max(), 'sum of all terms', np.abs(p).sum())
print('largest results', np.abs(t).max(), 'smallest rms of a column', np.sqrt((t**2).mean(0)).min())
print('without its bias', t[r, d] - b[d], 'neural', y[r, d] - b[d])
h = x.astype('f2').astype('f8') @ w.astype('f2').astype('f8').T
print('exact sums of rounded numbers', np.sqrt(((h + b - t)**2).sum() / (t**2).sum()), 'and rounded', np.sqrt(((h.astype('f2') + b - t)**2).sum() / (t**2).sum()))
