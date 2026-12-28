"""Does the model count and find places better with more pieces of a picture? Dots (3 to 9) and letters in a table, drawn with numpy at a high resolution. count.py OUT SIZES..."""
import sys, json, time, math, random, warnings, numpy as np; warnings.filterwarnings('ignore'); np.seterr(all='ignore')
S = os.environ['S'] + '/t/eye/'; sys.path.insert(0, S + 'work'); import score, look, subprocess, os
r = score.Reader(); m = r.m; m.eye(S + 'work/a3.eyes'); D = S + 'count/'; rng = random.Random(11); W = 1152; items = []
Y, X = np.mgrid[0:W, 0:W].astype('f4')
def dots(n, others):
    a = np.full((W, W, 3), 255, 'f4'); q = []
    while len(q) < n + others:
        x, y = rng.uniform(90, W - 90), rng.uniform(90, W - 90)
        if all(math.hypot(x - u, y - v) > 150 for u, v in q): q.append((x, y))
    for i, (x, y) in enumerate(q):
        k = np.clip(56 - np.hypot(X - x, Y - y), 0, 1) if i < n else np.clip(50 - np.maximum(abs(X - x), abs(Y - y)), 0, 1); a += k[..., None] * (np.array([39, 174, 96] if i < n else [230, 126, 34], 'f4') - a)
    return a.astype('u1')
for n in range(3, 10):
    for j in range(3): items.append((f'dots {n}', dots(n, 0 if j < 2 else 4), 'Quanti cerchi verdi ci sono? Rispondi solo con un numero.', str(n)))
def letters(i):
    s = [rng.sample('ABCDEFGHJKLMNPRSTUVZ', 5) for _ in range(5)]; b = ''.join(f'<text x="{130 + 222 * c}" y="{160 + 222 * w}" font-size="70" text-anchor="middle">{s[w][c]}</text>' for w in range(5) for c in range(5))
    open(D + f'g{i}.svg', 'w').write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{W}" viewBox="0 0 {W} {W}" font-family="Helvetica"><rect width="{W}" height="{W}" fill="white"/>{b}</svg>')
    subprocess.run(['qlmanage', '-t', '-s', str(W), '-o', D, D + f'g{i}.svg'], capture_output=True); return look.bmp(D + f'g{i}.svg.png'), s
for i in range(4):
    a, s = letters(i)
    for _ in range(3): w, c = rng.randrange(5), rng.randrange(5); items.append((f'letter {w + 1},{c + 1}', a, f'Quale lettera sta nella riga {w + 1}, colonna {c + 1}? Rispondi solo con la lettera.', s[w][c]))
plain = [int(i) for i in m.chat([dict(role='user', content='QQQ')])]; mark = r.enc('QQQ'); at = next(i for i in range(len(plain)) if plain[i:i + len(mark)] == mark); res = {}
for name, a, q, want in items:
    line = f'{name}:'
    for size in map(int, sys.argv[2:]):
        os.putenv('ZD_FORCE', str(size)); p = m.see(a, 1024); ids = plain[:at] + r.enc('<|vision_start|>', True) + [int(i) for i in p.ids] + r.enc('<|vision_end|>', True) + r.enc(q) + plain[at + len(mark):]; s = m.session(len(ids) + 8); h = s.append(ids)
        z = np.asarray(m.scores(h), 'f8').ravel(); z -= z.max(); t = r.enc(want)[0]; u = float(np.log(np.exp(z).sum()) - z[t]); g = m.decode([int(z.argmax())]); s.close(); res.setdefault((name.split()[0], size), []).append((u, g.strip() == want)); line += f' {p.rows * p.columns}:{g}{"" if g.strip() == want else "*"} {u:.2f}'
    print(line, want, flush=True)
for k, v in sorted(res.items()): print(k, f'loss {np.mean([x[0] for x in v]):.3f}, right {sum(x[1] for x in v)} of {len(v)}')
json.dump({f'{k[0]} {k[1]}': v for k, v in res.items()}, open(sys.argv[1], 'w'))
