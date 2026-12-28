"""judge.py EVERY FILE.npz...: how good the rounded predictors are on the 12 answers of gpt-oss. FILE `float`: the original"""
import glob, os, re, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; from quant import Few; from accept import choose
every, *files = sys.argv[1:]; every = int(every); last = np.load(S + '/t/oss/calib.npz')['z'][1].astype('f4'); m = zd.Model(S + '/t/oss/gpt-oss-20b.zdram', None, 0, int(3e9)); zd.power('auto')
z = np.load(S + '/t/flare/embed.npz'); E = z['x']; at = {int(t): i for i, t in enumerate(z['ids'])}; USE = [0, 1, 3, 5, 6, 8, 9]; texts, where, ids = [], [], []
for j in range(12):
    f = np.load(S + f'/t/draft/conv/a-{j}.npz'); texts.append(f['x'][:, USE]); ids.append(f['ids'])
    for t in range(int(f['prompt']), len(ids[-1]) - 4, every): where.append((j, t))
h = np.empty((len(where) * 4, 2880), 'f4'); h[:] = E[at[200019]]; want = np.array([ids[j][t + 1:t + 4] for j, t in where])
for i, (j, t) in enumerate(where): h[4 * i] = E[at[int(ids[j][t])]]
base = None
for name, Few.FIRST, Few.LAST in [(files[0], a, b) for a, b in ((16, 256), (16, 160), (16, 112), (8, 120), (4, 124), (4, 252))]:
    print(Few.FIRST, Few.LAST, end='  ')
    t0 = time.time(); d = Few(S + '/t/draft/dflare')
    if not name.startswith('float'):
        q = np.load(name); d.q = {k: tuple(q[f'{k}|{i}'] for i in range(4)) for k in sorted({x.split('|')[0] for x in q.files})}
    H = d.run(texts, where, h).reshape(-1, 4, 2880)[:, 1:].reshape(-1, 2880) / last; top, score = (np.concatenate(v) for v in zip(*(m.select(H[i:i + 256], 40, False) for i in range(0, len(H), 256)))); top, score = top.reshape(-1, 3, 40), score.reshape(-1, 3, 40)
    p = np.exp(score - score[:, :, :1]); p /= p.sum(2, keepdims=True); hit = top == want[..., None]; nll = -np.log(np.where(hit.any(2), (p * hit).sum(2), 1e-3)).mean(0); right = np.cumprod(np.array([[choose(top[i, k], score[i, k], j, t + 1 + k) for k in range(3)] for i, (j, t) in enumerate(where)]) == want, 1)
    base = H if base is None else base; e = ((H - base)**2).sum() / ((base - base.mean(0))**2).sum(); print(f'{os.path.basename(name):22s} {len(where)} places: right', *(f'{v:.3f}' for v in right.mean(0)), f'{right.sum(1).mean():.3f} words;  surprise', *(f'{v:.3f}' for v in nll), f'mean {nll.mean():.4f};  error {e:.4f};  {time.time() - t0:.0f} s', flush=True)
