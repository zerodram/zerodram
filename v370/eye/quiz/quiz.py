"""The quiz with the original eye (its own number of tokens), with the original at our number of tokens, and with ours as in the app: greedy answers, and the loss of the right one"""
import os
import sys, json, time, warnings, numpy as np; warnings.filterwarnings('ignore'); np.seterr(all='ignore')
S = os.environ['S'] + '/t/eye/'; sys.path.insert(0, S + 'work')
import look, vit, score, zerodram as zd
r = score.Reader(); m = r.m; m.eye(S + 'work/a3.eyes'); D = S + 'quiz/'; items = json.load(open(D + 'quiz.json')); only = sys.argv[2:] ; out = []
plain = [int(i) for i in m.chat([dict(role='user', content='QQQ')])]; mark = r.enc('QQQ'); at = next(i for i in range(len(plain)) if plain[i:i + len(mark)] == mark)
vec = {}
def pictures(n):
    if n in vec: return vec[n]
    rgb = look.bmp(D + n + '.png'); ours = m.see(rgb, 0); v, a, b = vit.see(rgb); w, c, d = vit.see(rgb, most=ours.rows * ours.columns * 1024, least=65536); assert (c, d) == (ours.rows, ours.columns), (c, d, ours.rows, ours.columns)
    vec.clear(); vec[n] = dict(original=([int(i) for i in m.picture(v[:, score.order], a, b).ids], f'{a}x{b}'), same=([int(i) for i in m.picture(w[:, score.order], c, d).ids], f'{c}x{d}'), ours=([int(i) for i in ours.ids], f'{c}x{d}')); return vec[n]
end = set(r.enc('<|im_end|>', True)); right = {}
for n, q, a in items:
    if only and n not in only: continue
    line = f'{n}: {a!r}'
    for k, (ids, size) in pictures(n).items():
        p = plain[:at] + r.enc('<|vision_start|>', True) + ids + r.enc('<|vision_end|>', True) + r.enc(q) + plain[at + len(mark):]; s = m.session(len(p) + 80); h = s.append(p); f = s.fork(); t = r.enc(a) + list(end)
        x = [h] + list(zd.run([(f, t[:-1])])[0]) if len(t) > 1 else [h]; u = 0
        for i, y in zip(t, x): z = np.asarray(m.scores(y), 'f8').ravel(); z -= z.max(); u += float(np.log(np.exp(z).sum()) - z[i])
        g = []
        for _ in range(16):
            i = int(m.select(h, 1, True)[0][0][0])
            if i in end: break
            g.append(i); h = s.append([i])
        s.close(); f.close(); text = m.decode(g); right.setdefault(k, []).append((u, text)); out.append(dict(name=n, q=q, a=a, eye=k, size=size, loss=u, text=text)); line += f' | {k} {size} {u:.2f} {text!r}'
    print(line, flush=True)
json.dump(out, open(sys.argv[1], 'w'), ensure_ascii=False)
for k, v in right.items(): print(k, f'mean loss of the right answer {np.mean([x[0] for x in v]):.3f}, median {np.median([x[0] for x in v]):.3f}')
