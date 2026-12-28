"""couple.py [WEIGHTS]: how often does the guess agree with the model, when both draw with the same random numbers? Three ways to draw."""
import sys; saved = sys.argv[1] if len(sys.argv) > 1 else ''
sys.argv = ['x', '-', 'table=table1/'] + (['start=' + HERE_ + saved for HERE_ in [__import__('os').environ['S'] + '/t/again/']] if saved else [])
exec(open('train2.py').read().split("if __name__ == '__main__'")[0])
def cut(score, T, top_p=.95):
    """Chances after temperature and top_p, sorted by score. [n, k]"""
    w = np.exp((score - score[:, :1]) / T); w /= w.sum(1, keepdims=True); before = np.cumsum(w, 1) - w; w[before >= top_p] = 0; return w / w.sum(1, keepdims=True)
def ranks(pi, p, qi, q):
    """Inverse of the sums in the order of the scores, one common number."""
    out = np.zeros(len(p)); a1, b1 = np.cumsum(p, 1), np.cumsum(q, 1); a0, b0 = a1 - p, b1 - q
    for i in range(p.shape[1]):
        for j in range(q.shape[1]): out += (pi[:, i] == qi[:, j]) * np.clip(np.minimum(a1[:, i], b1[:, j]) - np.maximum(a0[:, i], b0[:, j]), 0, None)
    return out
def gumbel(pi, p, qi, q):
    out, tv = np.zeros(len(p)), np.zeros(len(p))
    for r in range(len(p)):
        P, Q = {int(i): x for i, x in zip(pi[r], p[r]) if x > 0}, {int(i): x for i, x in zip(qi[r], q[r]) if x > 0}; keys = set(P) | set(Q); tv[r] = sum(min(P.get(k, 0), Q.get(k, 0)) for k in keys)
        for i in set(P) & set(Q): out[r] += 1 / sum(max(P.get(k, 0) / P[i], Q.get(k, 0) / Q[i]) for k in keys)
    return out, tv
own_ = [t for t in train if '/own/' in t.H.filename][:14]; res = {}
for t in tests + own_:
    n = t.T - 1 - t.a; tok = t.k[t.a + 1:t.T]; y, *_ = L.forward(np.asarray(t.H[t.a:t.T - 1]).astype('f4'), np.asarray(V[tok]).astype('f4'), [slice(0, n)]); row = np.arange(n); row = row[t.a + row >= t.P - 1]; z = (y[row] * kap) @ head.T
    i = np.argpartition(-z, 40, 1)[:, :40]; s = np.take_along_axis(z, i, 1); o_ = np.argsort(-s, 1); i, s = np.take_along_axis(i, o_, 1), np.take_along_axis(s, o_, 1); place = t.a + row + 1; pi, ps = t.ids[place][:, :40], t.score[place][:, :40]
    for T in (.6,):
        p = cut(ps, T); line = []
        for bold in (.5, .75, 1.):
            K = 16
            q = cut(s[:, :K], T * bold); qi = ids[i[:, :K]]; g, tv = gumbel(pi, p, qi, q); line += [ranks(pi, p, qi, q).mean(), g.mean(), tv.mean()]
        best = np.where(pi == ids[i[:, :1]], p, 0).sum(1).mean(); res.setdefault(('test' if t in tests else 'own', T), []).append([best] + line)
for k, v in res.items(): print(k, 'most likely %.4f | bold .5: order %.4f gumbel %.4f at best %.4f | .75: %.4f %.4f %.4f | 1: %.4f %.4f %.4f' % tuple(np.mean(v, 0)))
for i, t in enumerate(tests): print(getattr(t, 'name', i), ' '.join('%.3f' % x for x in res['test', .6][i]))
