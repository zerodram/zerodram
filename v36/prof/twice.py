"""twice.py N [N ...]: the same process reads the beginning several times: the first time the programs are made."""
import os, sys, time, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
m = zd.Model(P, 0, 16 | 64, int(os.environ.get('MEMORY', '8590')) * 10**6)
ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
m.session(64).append(ids[:8])
for n in map(int, sys.argv[1:]):
    with m.session(n + 8) as s:
        t = time.time(); h = s.append(ids[:n]); t = time.time() - t
        a = time.time()
        for i in ids[n:n + 8]: s.append([i])
        print(n, 'tokens in %.2f s, %.0f per second; then 8 more in %.2f s; %.4f' % (t, n / t, time.time() - a, float(h[0])), flush=True)
print({k: v for k, v in m.stats().items() if k in ('least', 'experts_read', 'weights_held', 'limit')})
