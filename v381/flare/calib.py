"""calib.py OUT.npz EVERY SPEC...: rounds the predictor layer by layer with the texts of states/. SPEC like all4, mlp3, plain (no carrying of errors)"""
import glob, os, sys, time, numpy as np
S = os.environ['S']; from quant import Few, moments, rounded
out, every, *spec = sys.argv[1:]; every = int(every); t0 = time.time(); d = Few(S + '/t/draft/dflare'); z = np.load(S + '/t/flare/embed.npz'); E = z['x']; at = {int(t): i for i, t in enumerate(z['ids'])}
texts, where, ids = [], [], []
for j, p in enumerate(sorted(glob.glob(S + '/t/flare/states/*.npz'))):
    f = np.load(p); texts.append(f['x']); ids.append(f['ids'])
    for t in range(4 + j % every, len(ids[-1]), every): where.append((j, t))
h = np.empty((len(where) * 4, 2880), 'f4'); h[:] = E[at[200019]]
for i, (j, t) in enumerate(where): h[4 * i] = E[at[int(ids[j][t])]]
print(len(texts), 'texts', len(where), 'places', f'{time.time() - t0:.0f} s', flush=True)
def bits(name):
    b = 4
    for s in spec:
        for k, test in (('all', True), ('mlp', 'mlp' in name), ('down', 'down' in name), ('up', 'gate' in name), ('att', 'attn' in name)):
            if s.startswith(k) and s[len(k):].isdigit() and test: b = int(s[len(k):])
    return b
def watch(l, names, x):
    t = time.time(); H, mean, n = moments(x); W, b = d.rows(names); q, err = rounded(W, b, H, mean, bits(names[0]), carry='plain' not in spec); d.q[names[0]] = q; print(f'{names[0]:44s} {bits(names[0])} bits, {n} rows, error {err:.4f}  {time.time() - t:4.1f} s, {time.time() - t0:4.0f} s in all', flush=True)
d.run(texts, where, h, watch)
np.savez(out, **{f'{k}|{i}': v for k, q in d.q.items() for i, v in enumerate(q)}); print(f'{time.time() - t0:.0f} s')
