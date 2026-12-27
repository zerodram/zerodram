import os, sys, warnings, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path.insert(0, S + '/big/oss/large'); warnings.filterwarnings('ignore')
import gptoss as G, zerodram as zd
tag, text, n = sys.argv[1], sys.argv[2], int(sys.argv[3]); want = np.load(f'{S}/t/oss/long-{tag}{n}.npy')
with zd.Model(S + '/t/oss/gpt-oss-20b.zdram', 4, 0, int(5e9)) as m:
    ids = m.encode(open(text).read())[:n + 1]; w = G.Weights(S + '/t/hf/oss'); o = G.Original(w); at = np.arange(7, n, 8)
    soft = lambda s: (lambda q: q - np.log(np.exp(q).sum(1, keepdims=True)))(s.astype('d') - s.max(1, keepdims=True))
    p = np.concatenate([soft(o.scores(want[a:a + 32])) for a in range(0, len(at), 32)])
    ent = -(np.exp(p) * p).sum(1); K = {}
    for way in 'neural', 'processor':
        h = np.fromfile(f'{S}/t/ane/many-{tag}{way}{n}.bin', 'f4').reshape(len(at), -1)
        q = np.concatenate([soft(m.scores(np.ascontiguousarray(h[a:a + 32]))) for a in range(0, len(at), 32)]); K[way] = (np.exp(p) * (p - q)).sum(1)
    for a in range(0, len(at), 40):
        print('%5d-%5d' % (at[a] - 7, at[min(a + 39, len(at) - 1)]), 'entropy %.2f' % ent[a:a + 40].mean(), ' '.join('%s mean %.4f median %.4f' % (k, v[a:a + 40].mean(), np.median(v[a:a + 40])) for k, v in K.items()))
    worst = np.argsort(-K['processor'])[:12]
    for i in worst: print(at[i], 'KL %.3f / %.3f' % (K['processor'][i], K['neural'][i]), 'p(best) %.3f' % np.exp(p[i].max()), repr(m.decode([int(x) for x in ids[max(0, at[i] - 7):at[i] + 1]]))[:90], '->', repr(m.decode([int(p[i].argmax())])))
