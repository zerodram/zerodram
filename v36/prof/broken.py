"""broken.py TEXTFILE N...: loss of the next 40 tokens after a text of N tokens, read by the neural engine (1) or the processor (0)"""
import os, sys, time, numpy as np, zerodram as zd
M = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
text = open(sys.argv[1]).read()
MORE = 40
def loss(m, s, ids, n):
    h = s.append(ids[:n]); out = 0.
    for i in range(MORE):
        x = np.asarray(m.scores(h), np.float64).ravel(); x -= x.max(); out += np.log(np.exp(x).sum()) - x[ids[n + i]]
        h = s.append([ids[n + i]])
    return out / MORE
for way in os.environ.get('WAYS', '64,0').split(','):
    with zd.Model(M, 8, int(way), 8_590_000_000) as m:
        ids = [int(i) for i in m.encode(text)]
        for n in map(int, sys.argv[2:]):
            n = min(n, len(ids) - MORE)
            s = m.session(n + 64); t = time.time(); x = loss(m, s, ids, n)
            print(f'way {way} after {n} of {len(ids)}: loss {x:.3f}  ({time.time() - t:.1f} s, neural {m.stats().get("neural")})', flush=True); s.close()
