"""Four texts that had no part in the rounding: how surprised is the model by the words that stand in a picture, with the original eye and with the small one?"""
import os
import sys, json, numpy as np, time, warnings; warnings.filterwarnings('ignore'); np.seterr(all='ignore')
import look, vit, score, zerodram as zd
S = os.environ['S'] + '/t/eye/'; X = S + 'text/'; TEXT = json.load(open(X + 'texts2.json')); A = dict(trains=94, code=115, notes=105, recipe=125)
r = score.Reader(); m = r.m; m.eye(S + 'work/a3.eyes'); back = np.argsort(score.order); all_ = {}
def surprise(ids, text): # like score.Reader.surprise, with tokens that exist already
    ids = r.a + ids + r.b; t = r.enc(text); s = m.session(len(ids) + len(t) + 8); h = [s.append(ids)]; out = []
    for i in range(0, len(t), 32): h.extend(zd.run([(s, t[i:i + 32])])[0])
    for k, x in zip(t, h): z = np.asarray(m.scores(x), 'f8').ravel(); z -= z.max(); out.append(float(np.log(np.exp(z).sum()) - z[k]))
    s.close(); return np.array(out)
for scale in map(float, sys.argv[1:]):
    for n, text in TEXT.items():
        rgb = look.bmp(X + n + '.png'); area = max(64, round(A[n] * scale)); t = time.time(); v, rows, cols = vit.see(rgb, most=area * 1024, least=65536); t = time.time() - t
        exact = r.surprise(v, rows, cols, text); p = m.see(rgb, area); small = surprise([int(i) for i in p.ids], text); assert (p.rows, p.columns) == (rows, cols), (p.rows, p.columns, rows, cols)
        blind = r.surprise(None, 0, 0, text) if scale == 1 else np.zeros(1)
        for k, u in (('original', exact), ('small', small), ('blind', blind)): all_.setdefault((scale, k), []).append(u)
        print(f'{scale} {n} {rows}x{cols}: original {exact.mean():.4f} ({(exact > .7).sum()} wrong), small {small.mean():.4f} ({(small > .7).sum()}), blind {blind.mean():.2f} | {len(exact)} tokens, reference {t:.1f} s', flush=True)
for k, u in all_.items():
    u = np.concatenate(u); print(k, f'{u.mean():.4f}, {(u > .7).sum()} of {len(u)} with less than half of all chances')
