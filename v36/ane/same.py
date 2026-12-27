"""Reads a text with and without the neural engine and compares what comes next."""
import os, sys, time, numpy as np, zerodram as zd
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
lib = '/private/tmp/claude-501/s/054643510231/scratchpad/big/neuralbuild/libzerodram_neural.dylib'
text = open('/private/tmp/claude-501/s/054643510231/scratchpad/t/read/pdf.txt').read()
n, more = int(sys.argv[1]), 24
def run(neural, power='full'):
    os.environ.pop('ZERODRAM_NEURAL', None)
    if neural: os.environ['ZERODRAM_NEURAL'] = lib
    m = zd.Model(P, 0, 16, 8590 * 10**6)
    ids = m.encode(text).tolist()
    m.session(64).append(ids[:8])  # what happens only once
    with m.session(n + more + 8) as s:
        t = time.time()
        h = s.append(ids[:n])
        t = time.time() - t
        out = [m.scores(h[None] if h.ndim == 1 else h[-1:])[0].astype('f8')]
        for i in ids[n:n + more]:
            h = s.append([i])
            out.append(m.scores(h[None] if h.ndim == 1 else h[-1:])[0].astype('f8'))
    return t, np.array(out)
def logp(x): x = x - x.max(1, keepdims=True); return x - np.log(np.exp(x).sum(1, keepdims=True))
a = run(True); print('neural engine %.2f s, %.0f tokens per second' % (a[0], n / a[0]), flush=True)
if len(sys.argv) > 2: sys.exit()
b = run(False); print('processor     %.2f s, %.0f tokens per second' % (b[0], n / b[0]), flush=True)
p, q = logp(b[1]), logp(a[1])
kl = (np.exp(p) * (p - q)).sum(1)
print('KL mean %.6f, first %.6f, largest %.6f; same best token %.3f' % (kl.mean(), kl[0], kl.max(), (p.argmax(1) == q.argmax(1)).mean()))
