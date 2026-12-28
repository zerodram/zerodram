"""sieve2.py NAME TRAIN BYTES...: groups of numbers with 16 centres each (4 bits), as many numbers per group as their energy allows"""
import sys, time, numpy as np
np.seterr(all='ignore'); name, train = sys.argv[1], float(sys.argv[2]); W = np.load(f'sieve/{name}.table.npy'); H = np.load(f'sieve/{name}.states.npy'); V, D = W.shape; t0 = time.time(); turned = 'plain' not in sys.argv
n = int(len(H) * train); A, B = H[:n], H[n:]; rng = np.random.default_rng(0); B = B[rng.permutation(len(B))[:384]]; Ch = (A.T @ A).astype('f8') / n
true = W @ B.T; order = np.argpartition(-true, 40, 0)[:40]; best = np.take_along_axis(true, order, 0); o = np.argsort(-best, 0); order, best = np.take_along_axis(order, o, 0), np.take_along_axis(best, o, 0)
p = np.exp((best - best[:1]) / .6); p /= p.sum(0); inside = np.cumsum(p, 0) - p < .95
W = W - W.mean(0)
if turned: e, F = np.linalg.eigh(Ch + .02 * np.trace(Ch) / D * np.eye(D)); g = np.sqrt(e)
else: F, g = np.eye(D), np.sqrt(np.diag(Ch) + .02 * np.trace(Ch) / D)
w = W @ (F * g).astype('f4'); h = B @ (F / g).astype('f4'); E = (w * w).mean(0); s = np.argsort(-E); w, h, E = w[:, s], h[:, s], E[s]; del W
print(name, f'{V} words, {D} numbers, {n} states, spread of the scores {(true.std(0)).mean():.2f}, whole error if nothing is known {np.sqrt(E.sum()):.2f}; {time.time() - t0:.0f} s', 'turned' if turned else 'as it is')
some = rng.permutation(V)[:24000]
def centres(x, rounds=8):  # x [n, groups, size] -> [groups, 16, size]
    n, G, k = x.shape; c = x[rng.permutation(n)[:16]].transpose(1, 0, 2).copy()
    if k == 1: c = np.quantile(x[:, :, 0], (np.arange(16) + .5) / 16, 0).T[:, :, None].astype('f4')
    for _ in range(rounds):
        a = near(x, c)
        for j in range(16): m = a == j; q = m.sum(0); c[:, j] = np.where(q[:, None] > 0, np.einsum('ng,ngk->gk', m, x) / np.maximum(q, 1)[:, None], c[:, j])
    return c
def near(x, c):
    d = np.einsum('gjk,gjk->gj', c, c)[None] - 2 * np.einsum('ngk,gjk->ngj', x, c, optimize=True); return d.argmin(2)
for size in [int(a) for a in sys.argv[3:] if a.isdigit()]:
    codes = 2 * size; lo, hi = 1e-12, E[0]
    def plan(theta):
        b = .5 * np.log2(np.maximum(E / theta, 1e-30)); return [int((b >= 4).sum()), int(((b >= 2.4) & (b < 4)).sum()), int(((b >= 1.2) & (b < 2.4)).sum()), int(((b >= .6) & (b < 1.2)).sum()), int(((b >= .15) & (b < .6)).sum())]
    cost = lambda c: 2 * c[0] + c[1] + c[2] / 2 + c[3] / 4 + c[4] / 8
    for _ in range(60): mid = np.sqrt(lo * hi); lo, hi = (mid, hi) if cost(plan(mid)) > codes else (lo, mid)
    c = plan(hi); at = 0; guess = np.zeros((V, h.shape[0]), 'f4'); used = 0
    for k, m in zip((0, 1, 2, 4, 8), c):
        if k > 1: m = m // k * k
        if not m: continue
        x = w[:, at:at + m]; y = h[:, at:at + m]; at += m; K = max(k, 1); x = x.reshape(V, -1, K); used += x.shape[1] * (2 if k == 0 else 1)
        for step in range(0, x.shape[1], 64):
            z = x[:, step:step + 64]; C = centres(z[some]); a = near(z, C); q = np.take_along_axis(C[None], a[:, :, None, None], 2)[:, :, 0] if False else np.stack([C[i][a[:, i]] for i in range(z.shape[1])], 1)
            if k == 0: r = z - q; C = centres(r[some]); a = near(r, C); q = q + np.stack([C[i][a[:, i]] for i in range(z.shape[1])], 1)
            guess += q.reshape(V, -1) @ y[:, step * K:(step + z.shape[1]) * K].T
    e = np.take_along_axis(guess, order, 0) - best; e -= np.median(e, 0)  # the same for all words: does not matter
    rank = np.array([[int((guess[:, i] > guess[order[j, i], i]).sum()) if inside[j, i] else 0 for j in range(40)] for i in range(B.shape[0])]); line = []
    for N in (32, 64, 128, 256, 512): miss = (rank >= N) & inside.T; line.append(f'{N}: {miss.any(1).mean():.4f}/{(p.T * miss).sum(1).mean():.5f}')
    print(f'{size} bytes a word, {V * size / 1e6:5.1f} MB, {used} codes, numbers with 8, 4, 2, 1, .5 bits: {c}: error {e.std():.2f}; missing', '  '.join(line), f'{time.time() - t0:.0f} s', flush=True)
