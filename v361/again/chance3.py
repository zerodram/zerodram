"""chance2.py WEIGHTS FACTOR: how sure is a guess, for the first one and later ones of a line. The guess is drawn with FACTOR times the temperature of the answer."""
import sys; saved, factor, WHO = sys.argv[1], float(sys.argv[2]), (sys.argv[3] if len(sys.argv) > 3 else '')
sys.argv = ['x', '-', 'table=table1/', 'sets=own,cal', 'start=' + __import__('os').environ['S'] + '/t/again/' + saved]
exec(open('train.py').read().split("if __name__ == '__main__'")[0])
def cut(score, T, top_p=.95):
    w = np.exp((score - score[:, :1]) / T); w /= w.sum(1, keepdims=True); before = np.cumsum(w, 1) - w; w[before >= top_p] = 0; return w / w.sum(1, keepdims=True)
got = []; keep_judge = judge
def judge(y, s, out, weight, need):
    got.append((y.copy(), weight.copy())); return keep_judge(y, s, out, weight, False)
lit = lambda p: np.log(p / (1 - p)); clip = lambda p: np.clip(p, .01, .97); own_ = [t for t in train if '/own/' in t.H.filename and t.name not in ()][:12] ; rows = {}
def depths(t):
    """y and places for the first guess and those after right ones, as in training."""
    n = t.T - 1 - t.a; H, tok = np.asarray(t.H[t.a:t.T - 1]).astype('f4'), t.k[t.a + 1:t.T]; row, past, parts = np.arange(n), None, [slice(0, n)]
    for d in range(3):
        y, h, now, _ = L.forward(H, np.asarray(V[tok]).astype('f4'), parts, d, past); place = t.a + row + 1 + d; z = np.concatenate([(y[a:a + 256] * kap) @ head.T for a in range(0, len(y), 256)]); best = ids[z.argmax(1)]; use = t.a + row >= t.P - 1
        yield d, z[use], place[use]
        ok = np.flatnonzero((place + 2 < t.T) & (best == t.k[np.minimum(place + 1, t.T - 1)])); 
        if len(ok) < 4: return
        past = [(now[0][0], now[0][1], row[ok], [])] if past is None else [(past[0][0], past[0][1], row[ok], [(a[ok], b[ok]) for a, b in past[0][3] + [now[0]]])]; H, row = h[ok], row[ok]; tok = t.k[t.a + row + 2 + d]; parts = [slice(0, len(ok))]
for t in ([x for x in tests if x.name == WHO] if WHO else tests):
    for d, z, place in depths(t):
        i = np.argpartition(-z, 16, 1)[:, :16]; s = np.take_along_axis(z, i, 1); o_ = np.argsort(-s, 1); i, s = np.take_along_axis(i, o_, 1), np.take_along_axis(s, o_, 1); pi, ps = t.ids[place][:, :40], t.score[place][:, :40]; qi = ids[i]; q1 = np.exp(s - s[:, :1]); q1 /= q1.sum(1, keepdims=True)
        rows.setdefault((0, min(d, 1)), []).append(np.c_[np.ones(len(z)), pi[:, 0] == qi[:, 0], q1[:, 0]])
        for T in (.6,):
            p, q = cut(ps, T), cut(s, T * factor); out = []
            for r in range(len(z)):
                P, Q = {int(a): b for a, b in zip(pi[r], p[r]) if b > 0}, {int(a): b for a, b in zip(qi[r], q[r]) if b > 0}; keys = set(P) | set(Q)
                for c, k in enumerate(qi[r]):
                    k = int(k)
                    if k in Q: out.append((Q[k], (1 / sum(max(P.get(j, 0) / P[k], Q.get(j, 0) / Q[k]) for j in keys) / Q[k]) if k in P else 0., q1[r, c]))
            rows.setdefault((T, min(d, 1)), []).append(np.array(out))
def fit(X, y, w):
    b = np.zeros(X.shape[1])
    for _ in range(50): m = 1 / (1 + np.exp(-X @ b)); g = X.T @ (w * (y - m)); h = (X * (w * m * (1 - m))[:, None]).T @ X; b += np.linalg.solve(h + 1e-6 * np.eye(len(b)), g)
    m = np.clip(1 / (1 + np.exp(-X @ b)), 1e-6, 1 - 1e-6); return b, -(w * (y * np.log(m) + (1 - y) * np.log(1 - m))).sum() / w.sum()
for (T, d), r in sorted(rows.items()):
    w, y, a = np.concatenate(r).T; base = lit(clip(a)); m = 1 / (1 + np.exp(-base)); b = 0.; now_ = -(w * (y * np.log(m) + (1 - y) * np.log(1 - m))).sum() / w.sum()
    for _ in range(50): m = 1 / (1 + np.exp(-base - b)); b += (w * (y - m)).sum() / (w * m * (1 - m)).sum()
    off = -(w * (y * np.log(m) + (1 - y) * np.log(1 - m))).sum() / w.sum(); c, e = fit(np.stack([np.ones_like(w), base], 1), y, w)
    print(f'temperature {T}, {"later" if d else "first"} guess: right {(w * y).sum() / w.sum():.4f}, as it is {now_:.4f}, offset {b:.2f}: {off:.4f}, line {c.round(2)}: {e:.4f}')
