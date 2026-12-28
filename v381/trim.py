"""trim.py STEP VARIANT...: DFlare with shorter blocks (b5), a shorter memory (w128), without layers (s3,s5), fewer bits (q4). Same places for all"""
import ctypes, os, re, sys, time, numpy as np, zerodram as zd
np.seterr(all='ignore'); S = os.environ['S'] + ''; from draft import Draft; from accept import choose
step, *variants = sys.argv[1:]; step = int(step); d = Draft(S + '/t/draft/dflare'); last = np.load(S + '/t/oss/calib.npz')['z'][1].astype('f4'); m = zd.Model(S + '/t/oss/gpt-oss-20b.zdram', None, 0, int(3e9)); zd.power('auto')
def embed(ids):
    a = np.array(ids, 'i8'); o = np.empty((len(a), 2880), 'f4'); m.dll.zd_embed.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_int, ctypes.c_void_p]; m.dll.zd_embed(m.h, a.ctypes.data, len(a), o.ctypes.data); return o
mask = embed([d.mask])[0]; full = dict(d.t); import draft
def fewer(bits):  # every column (output) with its own step, the least error
    for k, w in full.items():
        if w.ndim == 2 and 'proj' in k:
            best, err = None, None
            for c in (2.0, 2.4, 2.8, 3.2, 3.8, 4.6):
                s = c * w.std(1, keepdims=True) / (2**(bits - 1) - .5); q = np.clip(np.round(w / s), -2**(bits - 1), 2**(bits - 1) - 1) * s; e = ((q - w)**2).sum(1, keepdims=True)
                best, err = (q, e) if best is None else (np.where(e < err, q, best), np.minimum(e, err))
            d.t[k] = best.astype('f4')
F = [f'conv/a-{k}.npz' for k in range(12)]; texts = [(int(re.search(r'-(\d+)\.npz', f)[1]), np.load(f)) for f in F]; texts = [(k, z['ids'], int(z['prompt']), z['x']) for k, z in texts]
for v in variants:
    t0 = time.time(); n = 8; window = 0; d.t.update(full); skip = []; d.first = 0
    for a in v.split(','):
        if a[0] == 'b': n = int(a[1:])
        if a[0] == 'w': window = int(a[1:])
        if a[0] == 'f': d.first = int(a[1:])
        if a[0] == 's': skip.append(int(a[1:]))
        if a[0] == 'q': fewer(int(a[1:]))
    d.skip = skip; runs, five = [], []
    pasts = [d.context(x) for _, _, _, x in texts]; places = [(j, t) for j, (_, ids, P, _) in enumerate(texts) for t in range(P, len(ids) - 8, step)]; e = np.stack([embed([texts[j][1][t]])[0] for j, t in places]); H = []
    for i in range(0, len(places), 128):
        c = places[i:i + 128]; H.append(d.blocks(np.concatenate([e[i:i + 128, None], np.broadcast_to(mask, (len(c), n - 1, 2880))], 1), [(pasts[j], t) for j, t in c], window)[:, 1:])
    H = np.concatenate(H).reshape(-1, 2880) / last; top, score = (np.concatenate(q) for q in zip(*(m.select(H[i:i + 128], 40, False) for i in range(0, len(H), 128)))); top, score = top.reshape(-1, n - 1, 40), score.reshape(-1, n - 1, 40); want = np.stack([texts[j][1][t + 1:t + n] for j, t in places])
    same = np.array([[choose(top[i, q], score[i, q], texts[j][0], t + 1 + q) for q in range(n - 1)] for i, (j, t) in enumerate(places)]) == want; runs.append(np.cumprod(same, 1)); five.append((top[:, :, :5] == want[..., None]).any(2))
    r, f = np.concatenate(runs), np.concatenate(five); print(f'{v:14s} {len(r)} places:', *(f'{q:.3f}' for q in r.mean(0)), f' words per pass {1 + r.sum(1).mean():.2f}, up to 4 rows {1 + r[:, :3].sum(1).mean():.3f}; among five', *(f'{q:.2f}' for q in f.mean(0)), f' {time.time() - t0:.0f} s', flush=True)
