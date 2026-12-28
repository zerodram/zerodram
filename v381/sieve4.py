"""sieve4.py NAME TRAIN M SCAN SECOND: two looks. The first one at all words, with few bytes each, the second one with more bytes at the best of them"""
import sys, time, numpy as np
np.seterr(all='ignore'); name, train, M, scan, second = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]); t0 = time.time()
W = np.load(f'sieve/{name}.table.npy'); H = np.load(f'sieve/{name}.states.npy', mmap_mode='r'); V, D = W.shape; n = int(len(H) * train); rng = np.random.default_rng(0)
A = np.array(H[np.sort(rng.permutation(n)[:16000])]); B = np.array(H[n:]); B = B[rng.permutation(len(B))[:int(sys.argv[6]) if len(sys.argv) > 6 else 1024]]
def best40(W, B):
    ids, val = [], []
    for i in range(0, len(B), 256): s = W @ B[i:i + 256].T; o = np.argpartition(-s, 40, 0)[:40]; v = np.take_along_axis(s, o, 0); q = np.argsort(-v, 0); ids.append(np.take_along_axis(o, q, 0)); val.append(np.take_along_axis(v, q, 0))
    return np.concatenate(ids, 1), np.concatenate(val, 1)
order, best = best40(W, B); p = np.exp((best - best[:1]) / .6); p /= p.sum(0); inside = np.cumsum(p, 0) - p < .95; middle = W.mean(0); W -= middle; sw = np.sqrt((W * W).mean(0))
X = A[:6000] * sw; C = X.T @ X; e, F = np.linalg.eigh(C.astype('f8')); P = F[:, ::-1][:, :M].T.astype('f4'); top = (W / sw) @ P.T; step = np.abs(top).max(0) / 127; top = np.round(top / step) * step; apart = (B * sw) @ P.T
A = A - (A * sw) @ P.T @ P / sw; B = B - apart @ P / sw; g = np.sqrt((A * A).mean(0) + 1e-3 * (A * A).mean()); W *= g; h = B / g; print(name, V, D, f'{n} states before, {len(B)} for the test; {time.time() - t0:.0f} s', flush=True)
SIZES = (1, 2, 4, 8, 16); some = np.sort(rng.permutation(V)[:16384])
def near(x, c, a0=0):  # x [G, n, k], c [G, 16, k] -> [G, n]
    out = np.empty(x.shape[:2], 'u1'); cc = .5 * (c * c).sum(2)
    for a in range(0, x.shape[1], 16384): out[:, a:a + 16384] = (np.matmul(x[:, a:a + 16384], c.transpose(0, 2, 1)) - cc[:, None]).argmax(2)
    return out
def centres(x, rounds=8):
    G, n, k = x.shape; c = x[:, :16].copy() if k > 1 else np.quantile(x[:, :, 0], (np.arange(16) + .5) / 16, 1).T[:, :, None].astype('f4')
    for _ in range(rounds):
        a = near(x, c)
        for i in range(G):
            q = np.bincount(a[i], minlength=16)
            for d in range(k): c[i, :, d] = np.where(q > 0, np.bincount(a[i], x[i, :, d], 16) / np.maximum(q, 1), c[i, :, d])
    return c
def plan(E, codes):
    """How many numbers share a code: the more energy, the fewer. Returns the order of the numbers and how many groups of each size there are."""
    s = np.argsort(-E, kind='stable'); e = E[s]; lo, hi = 1e-15, float(e[0])
    def groups(theta):
        b = .5 * np.log2(np.maximum(e / theta, 1e-30)); c = [int((b >= 2.2).sum()), int(((b >= 1.2) & (b < 2.2)).sum()), int(((b >= .6) & (b < 1.2)).sum()), int(((b >= .25) & (b < .6)).sum()), int((b < .25).sum())]; out, more = [], 0
        for k, m in zip(SIZES, c): m += more; out.append(m // k); more = m % k
        return out
    for _ in range(60): mid = np.sqrt(lo * hi); lo, hi = (mid, hi) if sum(groups(mid)) > codes else (lo, mid)
    return s, groups(hi)
def coded(W, codes, h):
    E = np.zeros(D)
    for a in range(0, V, 16384): E += (W[a:a + 16384]**2).sum(0)
    s, c = plan(E / V, codes); at = 0; sums = np.zeros((V, len(h)), 'f4'); dot = np.zeros(V, 'f4'); size = np.zeros(V, 'f4')
    for k, m in zip(SIZES, c):
        for f in range(0, m, 32):
            i = s[at + f * k:at + min(m, f + 32) * k]; x = W[:, i].reshape(V, -1, k).transpose(1, 0, 2); C = centres(x[:, some]); a = near(x, C); q = np.stack([C[j][a[j]] for j in range(len(C))], 1).reshape(V, -1); sums += q @ h[:, i].T; y = W[:, i]; dot += (q * y).sum(1); size += (y * y).sum(1); W[:, i] = y - q
        at += m * k
    return sums, dot, c, E.sum() / V
whole = (W * W).sum(1); s1, d1, c1, E1 = coded(W, 2 * (scan - M), h); t1 = time.time(); left = (W * W).sum(1); print(f'first look {scan} bytes, groups of {SIZES}: {c1}; {left.mean() / E1:.3f} of the energy is left; {t1 - t0:.0f} s', flush=True)
s2, d2, c2, _ = coded(W, 2 * second, h); last = (W * W).sum(1); print(f'second look {second} bytes: {c2}; {last.mean() / E1:.3f} is left; {time.time() - t0:.0f} s', flush=True)
a = apart.T; one = top @ a + s1 * (whole / np.maximum(d1, .15 * whole))[:, None]; two = top @ a + (s1 + s2) * (whole / np.maximum(d1 + d2, .3 * whole))[:, None]
def lost(rank, N): miss = (rank >= N) & inside.T; return f'{miss.any(1).mean():.5f}/{(p.T * miss).sum(1).mean():.6f}'
R = np.zeros((one.shape[1], 40), int); R2 = R.copy()
for i in range(one.shape[1]):
    k = int(inside[:, i].sum()); mine = one[:, i]; R[i, :k] = [(mine > mine[o]).sum() for o in order[:k, i]]
    c = np.argpartition(-mine, 2048)[:2048]; t = two[c, i]; R2[i, :k] = [(t > two[o, i]).sum() for o in order[:k, i]]; R2[i, :k] = np.where(R[i, :k] >= 2048, 9999, R2[i, :k])
print('first look, not among the best', '  '.join(f'{N}: {lost(R, N)}' for N in (128, 512, 1024, 2048, 4096))); print('then the second, not among the best', '  '.join(f'{N}: {lost(R2, N)}' for N in (16, 32, 64, 128, 256)), f'{time.time() - t0:.0f} s')
near5 = [(one[:, i] > one[:, i].max() - 10).sum() for i in range(one.shape[1])]; print('words within 10 of the best at the first look: median, 90%, 99%', np.percentile(near5, (50, 90, 99)))
true = np.take_along_axis(two, order, 0) - best; true -= np.median(true[:3], 0); print('error of the second look for the best 40:', true.std().round(3))
words = np.load(f'sieve/{name}.token.npy'); norm = np.sqrt((np.load(f'sieve/{name}.table.npy', mmap_mode='r')[order[0, R2[:, 0] >= 128]]**2).sum(1)) if (R2[:, 0] >= 128).any() else []; bad = np.nonzero((R2 >= 64).any(1) & (inside.T & (R2 >= 64)).any(1))[0]
for i in bad: j = int(np.argmax(R2[i] >= 64)); print('lost:', 'state', i, 'token', int(words[order[j, i]]), f'chance {p[j, i]:.2f}, score {best[j, i]:.1f} (best {best[0, i]:.1f}, 40th {best[-1, i]:.1f}), rank {R[i, j]} then {R2[i, j]}; size of its row {np.sqrt(whole[order[j, i]]):.2f} (median {np.sqrt(np.median(whole)):.2f}); left {left[order[j, i]] / whole[order[j, i]]:.2f}, {last[order[j, i]] / whole[order[j, i]]:.2f}; size of the state {np.sqrt((h[i]**2).sum()):.1f} (median {np.median(np.sqrt((h**2).sum(1))):.1f})')
