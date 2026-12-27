"""sizes.py MODEL MEMORY N...: seconds to read N more tokens after a text, each time other ones, and the memory limit of the app."""
import sys, time, os, numpy as np, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
f = np.load(S + '/t/dna/texts.npz')
ids = np.concatenate([f[k] for k in f.files if len(f[k]) > 1000]).astype(int).tolist()
flags = int(os.environ.get('F', 0))
zd.power(os.environ.get('P', 'auto'))
with zd.Model(sys.argv[1], 8, flags, int(float(sys.argv[2]))) as m:
    time.sleep(float(os.environ.get('W', 3)))
    s = m.session(200000)
    at = 0
    pre = int(os.environ.get('PRE', 4096))
    t = time.time()
    s.append(ids[:pre])
    print(f'{pre:6d} first {time.time() - t:6.2f} s', flush=True)
    at = pre
    for n in map(int, sys.argv[3:]):
        text = [ids[(at + i) % len(ids)] for i in range(n)]
        a = m.stats()
        t = time.time()
        s.append(text)
        u = time.time() - t
        b = m.stats()
        r = (b.experts_read - a.experts_read) if hasattr(b, 'experts_read') else b['experts_read'] - a['experts_read']
        at += n
        print(f'{n:6d} {u:6.2f} s  {u / n * 1e3:6.2f} ms/token  experts read {r}', flush=True)
