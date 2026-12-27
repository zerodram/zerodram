"""three.py N [way ...]: what follows after N tokens of the document: exact (reference), processor, neural. Every way in a process of its own."""
import os, sys, time, subprocess, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
LIB = {'exact': S + '/t/prof/refbuild', 'processor': S + '/big/neuralbuild', 'neural': S + '/big/neuralbuild'}
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
n, more = int(sys.argv[1]), 48
def logp(x): x = x - x.max(1, keepdims=True); return x - np.log(np.exp(x).sum(1, keepdims=True))
if sys.argv[2] == 'run':
    import zerodram as zd
    m = zd.Model(P, 0, 16, 8590 * 10**6)
    ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
    m.session(64).append(ids[:8])
    with m.session(n + more + 8) as s:
        t = time.time(); h = s.append(ids[:n]); t = time.time() - t
        out = [m.scores(h[None] if h.ndim == 1 else h[-1:])[0].astype('f4')]
        for i in ids[n:n + more]:
            h = s.append([i]); out.append(m.scores(h[None] if h.ndim == 1 else h[-1:])[0].astype('f4'))
    np.save(sys.argv[3], np.array(out)); print('%.2f s, %.0f tokens per second' % (t, n / t))
    sys.exit()
got = {}
for w in sys.argv[2:]:
    f = f'{S}/t/ane/{w}{n}.npy'
    if w != 'exact' or not os.path.exists(f):
        e = dict(os.environ, ZERODRAM_LIBRARY=LIB[w] + '/libzerodram.dylib')
        e.pop('ZERODRAM_NEURAL', None)
        if w == 'neural': e['ZERODRAM_NEURAL'] = LIB[w] + '/libzerodram_neural.dylib'
        r = subprocess.run([sys.executable, sys.argv[0], str(n), 'run', f], env=e, capture_output=True, text=True)
        print(w, r.stdout.strip(), '' if not r.returncode else r.stderr[-400:], flush=True)
    got[w] = logp(np.load(f).astype('f8'))
p = got['exact']
for w, q in got.items():
    if w == 'exact': continue
    kl = (np.exp(p) * (p - q)).sum(1)
    print('%-10s against exact: KL mean %.6f, first %.6f, next 8 %.6f, largest %.6f; same best token %.3f' % (w, kl.mean(), kl[0], kl[1:9].mean(), kl.max(), (p.argmax(1) == q.argmax(1)).mean()))
