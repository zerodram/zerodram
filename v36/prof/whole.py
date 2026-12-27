"""whole.py MODEL N [MODE] [ways]: reads N tokens of the document with the neural engine and with the processor, compares the predictions after them. env MEMORY, MODE auto|full|cool"""
import os, sys, time, numpy as np, zerodram as zd, subprocess
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
P, n = sys.argv[1], int(sys.argv[2])
ways = sys.argv[3].split(',') if len(sys.argv) > 3 else ['neural', 'processor']
memory = int(float(os.environ.get('MEMORY', 8590)) * 1e6)
zd.power(os.environ.get('MODE', 'full'))
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
out = {}
text = open(S + '/t/read/' + os.environ.get('TEXT', 'pdf.txt')).read()
for way in ways:
    m = zd.Model(P, int(os.environ.get("THREADS", 0)), 16 + (64 if way == 'neural' else 0), memory)
    ids = m.encode(text).tolist()
    while len(ids) < n + 1: ids += ids
    h0 = heat()
    with m.session(n + 40) as s:
        s.append(ids[:8]); s.rewind(0)
        t = time.time(); h = s.append(ids[:n]); t = time.time() - t
        p = m.scores(h); p = np.exp(p - p.max()); p /= p.sum(); out[way] = p.astype(np.float64)
        st = m.stats()
        print(f'{way:9} {n} tokens in {t:.2f} s, {n / t:.0f} per second, {h0} -> {heat()} C, neural {st.get("neural")}, best {p.argmax()} {m.decode([int(p.argmax())])!r} {p.max():.3f}, loss {-np.log(p[ids[n]]):.3f}, read {st["experts_read"] if "experts_read" in st else ""}', flush=True)
        t = time.time(); g = []
        for _ in range(16):
            k = int(np.argmax(m.scores(h))); g.append(k); h = s.append([k])
        print('   ', repr(m.decode(g)), f'{16 / (time.time() - t):.1f}/s', flush=True)
    del m
if len(out) == 2:
    a, b = out['processor'], out['neural']
    print('KL %.5f' % float((a * (np.log(a + 1e-30) - np.log(b + 1e-30))).sum()))
