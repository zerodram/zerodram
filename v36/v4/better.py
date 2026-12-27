import sys, numpy as np
src = open('logs.py').read().split('# reads by reason')[0]
exec(src)
G = {}; R = {}; tok = -1
for k, a, b, v, t in ev1:
    if k == 2 and a == 0: tok += 1
    if k == 1: G[tok, a, b] = v
    if k == 0: R[tok, a] = v
T = tok + 1; lay = sorted({a for _, a in R}); print('layers', len(lay), 'tokens', T)
def top(v): return set(np.argpartition(-v, 6)[:6].tolist())
real = {k: top(v) for k, v in R.items()}
def score(f, name):
    out = []
    for i in range(3):
        c = [len(top(f(t, l, i)) & real[t, l]) for t in range(40, T) for l in lay if (t, l, i) in G and (t, l) in R]
        out.append(np.mean(c))
    print('%-34s' % name, ' '.join('%.3f' % x for x in out), 'right of 6 at distance 0 1 2')
score(lambda t, l, i: G[t, l, i], 'as it is')
for rate in 1 / 4, 1 / 8, 1 / 16, 1 / 32:
    bias = {}; B = {}
    for t in range(T):
        for l in lay:
            for i in range(3):
                if (t, l, i) not in G or (t, l) not in R: continue
                b = bias.get((l, i), np.zeros(256, 'f4')); B[t, l, i] = b
                bias[l, i] = b + rate * (R[t, l] - G[t, l, i] - b)
    score(lambda t, l, i: G[t, l, i] + B[t, l, i], 'with the mean error, rate %g' % rate)
# the last token's error at the same place, scaled
for w in .25, .5:
    score(lambda t, l, i: G[t, l, i] + (w * (R[t - 1, l] - G[t - 1, l, i]) if (t - 1, l, i) in G else 0), 'plus %g x the last error' % w)
# least squares of the forecast: real = a + b * forecast per layer and distance, does not change the order. A map between experts would.
