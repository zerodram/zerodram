"""read.py TOKENS neural|processor [MODEL]: reads the beginning of the document, full power."""
import os, sys, time, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
F = 16 + (64 if sys.argv[2] == 'neural' else 0)
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
n = int(sys.argv[1])
m = zd.Model(P, 0, F, 8590 * 10**6)
ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
m.session(64).append(ids[:8])
with m.session(n + 8) as s:
    t = time.time(); s.append(ids[:n]); t = time.time() - t
print(sys.argv[2], n, 'tokens in %.2f s, %.0f per second' % (t, n / t), {k: v for k, v in m.stats().items() if k in ('experts_read', 'experts_found', 'passes')})
del m
