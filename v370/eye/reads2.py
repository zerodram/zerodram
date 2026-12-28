"""How well does the model read the large pictures of the texts at different numbers of pieces?"""
import os
import sys, numpy as np, math, look, score; from score import TEXT
P = os.environ['S'] + '/t/eye/work/'; SIZE = dict(lesson=15, log=13, menu=17, letter=14); r = score.Reader(); r.m.eye(P + 'a3.eyes')
def surprise(p, text):
    m = r.m; ids = r.a + [int(i) for i in p.ids] + r.b; t = r.enc(text); s = m.session(len(ids) + len(t) + 8); h = [s.append(ids)]; out = []; import zerodram as zd
    for i in range(0, len(t), 32): h.extend(zd.run([(s, t[i:i + 32])])[0])
    for k, x in zip(t, h): z = np.asarray(m.scores(x), 'f8').ravel(); z -= z.max(); out.append(float(np.log(np.exp(z).sum()) - z[k]))
    s.close(); return np.array(out)
pics = {n: look.bmp(P + f'big/{n}.png') for n in TEXT}
for want in map(float, sys.argv[1:]):
    a = []; line = ''
    for n in TEXT:
        x = pics[n]; h, w = x.shape[:2]; k = max(64, round(h * w * (want / (3 * SIZE[n])) ** 2 / 1024)); p = r.m.see(x, k); u = surprise(p, TEXT[n]); a.append(u); line += f'{n} {p.rows}x{p.columns} {u.mean():.4f} ({(u > .7).sum()})  '
    a = np.concatenate(a); print(f'font {want:.0f} px: {line}| {a.mean():.4f}, wrong {(a > .7).sum()} of {len(a)}', flush=True)
