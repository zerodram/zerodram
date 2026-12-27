import numpy as np, sys
names = 'foto code tabella story riassunto'.split(); D = {n: np.load(f'g-{n}-full.npz') for n in names}
def runs(right, p, th, r, m):
    """tokens per time of a pass with one row"""
    i = c = k = 0; n = len(right)
    while i < n:
        if p[i] > th: c += r + m; i += 2 if right[i] else 1
        else: c += 1 + m; i += 1
        k += 1
    return n / c
def rerank(d, last=0., seen=0.):
    ids, lp, t, P = d['ids'], d['lp'].copy(), d['t'], int(d['P']); n = len(ids); pick = np.zeros(n, int); prob = np.zeros(n)
    for i in range(n):
        s = lp[i].copy(); before = t[:P + 1 + i]; s[ids[i] == before[-1]] -= last
        s[np.isin(ids[i], before)] += seen
        q = np.exp(s - s.max()); q /= q.sum() + max(0, 1 - np.exp(lp[i]).sum()); pick[i] = s.argmax(); prob[i] = q.max()
    return ids[np.arange(n), pick] == d['want'], prob
al = [np.concatenate(x) for x in zip(*[rerank(D[n]) for n in names])]
print('calibration: p, share of the positions, right'); b = np.digitize(al[1], [.2, .3, .4, .5, .6, .7, .8, .9, .97])
for k in range(10): 
    s = b == k
    if s.any(): print(f'  {al[1][s].mean():.2f} {s.mean():.3f} {al[0][s].mean():.3f}', end=';')
print()
for last, seen in ((0, 0), (1, 0), (2, 0), (4, 0), (0, .5), (0, 1), (0, 1.5), (2, .5), (2, 1), (2, 1.5)):
    v = {n: rerank(D[n], last, seen) for n in names}; print(last, seen, 'right', ' '.join(f'{v[n][0].mean():.3f}' for n in names), 'mean', round(np.mean([v[n][0].mean() for n in names]), 4))
print('gain with r = the time of two rows, m = .05')
for r in (1.55, 1.45, 1.35, 1.3, 1.25, 1.2):
    print(r, ' '.join(f'th {th}: ' + '/'.join(f'{runs(*rerank(D[n], 2, 1), th, r, .05):.2f}' for n in names) for th in (0, .3, .4, .5, .6)))
