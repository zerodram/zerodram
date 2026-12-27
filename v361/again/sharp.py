"""sharp.py [WEIGHTS]: the guess drawn with a lower temperature than the model uses, for both ways to draw."""
import sys; src = open('couple.py').read().split("own_ = [t for t")[0]; exec(src)
own_ = [t for t in train if '/own/' in t.H.filename][:10]; res = {}; F = (1, .7, .5, .35, .25, .15, .01)
for t in tests + own_:
    n = t.T - 1 - t.a; tok = t.k[t.a + 1:t.T]; y, *_ = L.forward(np.asarray(t.H[t.a:t.T - 1]).astype('f4'), np.asarray(V[tok]).astype('f4'), [slice(0, n)]); row = np.arange(n); row = row[t.a + row >= t.P - 1]; z = (y[row] * kap) @ head.T
    i = np.argpartition(-z, 16, 1)[:, :16]; s = np.take_along_axis(z, i, 1); o_ = np.argsort(-s, 1); i, s = np.take_along_axis(i, o_, 1), np.take_along_axis(s, o_, 1); place = t.a + row + 1; pi, ps = t.ids[place][:, :40], t.score[place][:, :40]; qi = ids[i]
    for T in (.6, 1.):
        p = cut(ps, T)
        for f in F:
            q = cut(s, T * f); g, _ = gumbel(pi, p, qi, q); res.setdefault(('test' if t in tests else 'own', T, f), []).append((ranks(pi, p, qi, q).mean(), g.mean()))
for w in ('test', 'own'):
    for T in (.6, 1.): print(w, T, ' '.join(f'{f}: {np.mean(res[w, T, f], 0)[0]:.4f} {np.mean(res[w, T, f], 0)[1]:.4f} |' for f in F))
