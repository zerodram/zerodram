import itertools, sys
sys.argv = ['x']; exec(open('choose3.py').read().split("if __name__")[0])
rng = np.random.default_rng(0); fold = rng.integers(0, 4, len(names)); W = dict(it=.5, en=.2, code=.15, xx=.15); out = []
for n in (65536,):
    for a, wide, b, wi in itertools.product((.4, .5, .6), (.5, .35, .25), (.3, .6, 1.2), (.15, .3)):
        got = {}
        for q in range(4):
            use = fold != q; ids, _ = pick(n, a, use, b=b, wide=wide, w_it=wi); has = np.zeros(V, bool); has[ids] = 1
            for i in np.flatnonzero(fold == q):
                k = kinds[i]
                if names[i].startswith('cal/t-'): k = 'texts'
                x = got.setdefault(k, [0, 0]); x[0] += float(soft[i][has].sum()); x[1] += float(soft[i].sum())
        r = {k: x / y for k, (x, y) in got.items()}; out.append((sum(W[k] * r[k] for k in W), a, wide, b, wi, r))
out.sort(key=lambda x: -x[0])
for x in out[:8] + out[-2:]: print(round(x[0], 4), 'own', x[1], 'power', x[2], 'prior', x[3], 'w_it', x[4], ' '.join(f'{k} {v:.4f}' for k, v in sorted(x[5].items())))
