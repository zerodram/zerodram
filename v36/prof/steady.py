"""steady.py TEXTFILE N TIMES [memory]: is the state after a text the same every time?"""
import os, sys, time, hashlib, numpy as np, zerodram as zd
M = os.environ.get('MODEL') or os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
text, n, times = open(sys.argv[1]).read(), int(sys.argv[2]), int(sys.argv[3])
memory = int(float(sys.argv[4])) if len(sys.argv) > 4 else 8_590_000_000
with zd.Model(M, 8, 64, memory) as m:
    ids = [int(i) for i in m.encode(text)][:n + 1]
    for _ in range(times):
        with m.session(n + 8) as s:
            t = time.time(); h = np.asarray(s.append(ids[:n]), np.float32); t = time.time() - t
            x = np.asarray(m.scores(h), np.float64).ravel(); x -= x.max()
            print(hashlib.sha256(h.tobytes()).hexdigest()[:12], 'next', int(x.argmax()), 'loss %.3f' % (np.log(np.exp(x).sum()) - x[ids[n]]), '%.2f s' % t, m.stats().get('neural'), flush=True)
