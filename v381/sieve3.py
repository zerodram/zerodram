"""sieve3.py NAME TRAIN M BYTES...: the M strongest directions of the states apart (8 bits each), the rest in groups of numbers with 16 centres; a scale for every word"""
import sys, time, numpy as np
np.seterr(all='ignore'); name, train, M = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]); W = np.load(f'sieve/{name}.table.npy'); H = np.load(f'sieve/{name}.states.npy'); V, D = W.shape; t0 = time.time()
n = int(len(H) * train); A, B = H[:n], H[n:]; rng = np.random.default_rng(0); B = B[rng.permutation(len(B))[:768]]
true = W @ B.T; order = np.argpartition(-true, 40, 0)[:40]; best = np.take_along_axis(true, order, 0); o = np.argsort(-best, 0); order, best = np.take_along_axis(order, o, 0), np.take_along_axis(best, o, 0)
p = np.exp((best - best[:1]) / .6); p /= p.sum(0); inside = np.cumsum(p, 0) - p < .95; W = W - W.mean(0); sw = np.sqrt((W * W).mean(0))
if M:
    X = A * sw; _, _, Vt = np.linalg.svd(X[rng.permutation(len(X))[:1500]], full_matrices=False); P = Vt[:M]  # directions in the numbers times the size of their column
    top = (W / sw) @ P.T; step = np.abs(top).max(0) / 127; top = np.round(top / step) * step; first = top @ (P @ (B * sw).T); A = A - (A * sw) @ P.T @ P / sw; B = B - (B * sw) @ P.T @ P / sw
else: first = 0
g = np.sqrt((A * A).mean(0) + 1e-3 * (A * A).mean()); w = W * g; h = B / g; E = (w * w).mean(0); s = np.argsort(-E); w, h, E = w[:, s], h[:, s], E[s]; del W
print(name, f'{V} words, {D} numbers, {n} states, {M} directions apart; error if nothing else is known {np.sqrt(E.sum()):.2f}; {time.time() - t0:.0f} s'); some = rng.permutation(V)[:20000]
def near(x, c): return (np.einsum('gjk,gjk->gj', c, c)[None] - 2 * np.einsum('ngk,gjk->ngj', x, c, optimize=True)).argmin(2)
def centres(x, rounds=7):
    n, G, k = x.shape; c = x[:16].transpose(1, 0, 2).copy()
    if k == 1: c = np.quantile(x[:, :, 0], (np.arange(16) + .5) / 16, 0).T[:, :, None].astype('f4')
    for _ in range(rounds):
        a = near(x, c)
        for j in range(16): m = (a == j).astype('f4'); q = m.sum(0); c[:, j] = np.where(q[:, None] > 0, np.einsum('ng,ngk->gk', m, x, optimize=True) / np.maximum(q, 1)[:, None], c[:, j])
    return c
for size in [int(a) for a in sys.argv[4:] if a.isdigit()]:
    codes = 2 * (size - M); lo, hi = 1e-12, E[0]
    def plan(theta):
        b = .5 * np.log2(np.maximum(E / theta, 1e-30)); return [int((b >= 4).sum()), int(((b >= 2.4) & (b < 4)).sum()), int(((b >= 1.2) & (b < 2.4)).sum()), int(((b >= .6) & (b < 1.2)).sum()), int(((b >= .1) & (b < .6)).sum())]
    cost = lambda c: 2 * c[0] + c[1] + c[2] / 2 + c[3] / 4 + c[4] / 8
    for _ in range(60): mid = np.sqrt(lo * hi); lo, hi = (mid, hi) if cost(plan(mid)) > codes else (lo, mid)
    c = plan(hi); at = 0; guess = np.zeros((V, h.shape[0]), 'f4'); used = 0; dot, whole = np.zeros(V, 'f4'), (w * w).sum(1)
    for k, m in zip((0, 1, 2, 4, 8), c):
        if k > 1: m = m // k * k
        if not m: continue
        x = w[:, at:at + m]; y = h[:, at:at + m]; at += m; K = max(k, 1); x = x.reshape(V, -1, K); used += x.shape[1] * (2 if k == 0 else 1)
        for f in range(0, x.shape[1], 64):
            z = x[:, f:f + 64]; C = centres(z[some]); a = near(z, C); q = np.stack([C[i][a[:, i]] for i in range(z.shape[1])], 1)
            if k == 0: r = z - q; C = centres(r[some]); a = near(r, C); q = q + np.stack([C[i][a[:, i]] for i in range(z.shape[1])], 1)
            q = q.reshape(V, -1); guess += q @ y[:, f * K:(f + z.shape[1]) * K].T; dot += np.einsum('ni,ni->n', q, z.reshape(V, -1))
    for scaled in (0, 1):
        e = guess * (whole / np.maximum(dot, .2 * whole))[:, None] if scaled else guess; e = e + first; line = []
        rank = np.array([[int((e[:, i] > e[order[j, i], i]).sum()) if inside[j, i] else 0 for j in range(40)] for i in range(B.shape[0])])
        for N in (32, 128, 512, 2048): miss = (rank >= N) & inside.T; line.append(f'{N}: {miss.any(1).mean():.4f}/{(p.T * miss).sum(1).mean():.5f}')
        print(f'{size} bytes a word, {V * size / 1e6:5.1f} MB, {used} codes {c} {"scaled" if scaled else "      "}: missing', '  '.join(line), f'{time.time() - t0:.0f} s', flush=True)
