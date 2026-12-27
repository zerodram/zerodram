"""long.py TAG TEXTFILE N: the original gpt-oss-20b in FP32 reads N tokens; how far are our two ways to read them?"""
import os, sys, time, warnings, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path.insert(0, S + '/big/oss/large'); warnings.filterwarnings('ignore')
import gptoss as G, zerodram as zd
tag, text, n = sys.argv[1], sys.argv[2], int(sys.argv[3]); keep = f'{S}/t/oss/long-{tag}{n}.npy'
with zd.Model(S + '/t/oss/gpt-oss-20b.zdram', 4, 0, int(5e9)) as m:
    ids = m.encode(open(text).read())[:n + 1]
    w = G.Weights(S + '/t/hf/oss'); o = G.Original(w); t = time.time()
    if not os.path.exists(keep): np.save(keep, o.run([np.asarray(ids[:n])])[0][7::8]); print('original: %.0f s' % (time.time() - t), flush=True)
    want = np.load(keep); at = np.arange(7, n, 8); nxt = np.asarray(ids)[np.minimum(at + 1, len(ids) - 1)]
    soft = lambda s: (lambda q: q - np.log(np.exp(q).sum(1, keepdims=True)))(s.astype('d') - s.max(1, keepdims=True))
    p = np.concatenate([soft(o.scores(want[a:a + 32])) for a in range(0, len(at), 32)]); r = np.arange(len(at)); print('original loss %.4f' % -p[r, nxt].mean())
    kl = {}
    for way in 'neural', 'processor':
        h = np.fromfile(f'{S}/t/ane/many-{tag}{way}{n}.bin', 'f4').reshape(len(at), -1)
        q = np.concatenate([soft(m.scores(np.ascontiguousarray(h[a:a + 32]))) for a in range(0, len(at), 32)]); kl[way] = k = (np.exp(p) * (p - q)).sum(1)
        far = np.sqrt(((h - want)**2).sum(1) / (want**2).sum(1))
        print('%-10s KL mean %.4f median %.4f 90%% %.4f; same best %.4f; loss %.4f; states differ by %.4f' % (way, k.mean(), np.median(k), np.quantile(k, .9), (p.argmax(1) == q.argmax(1)).mean(), -q[r, nxt].mean(), np.median(far)), flush=True)
    print('neural closer in %.3f of the places' % (kl['neural'] < kl['processor']).mean())
