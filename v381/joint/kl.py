"""kl.py REFERENCE.npz OTHER.npz...: how far the shares of all tokens are from those of the reference, in the chats and the answers"""
import os, sys, numpy as np, zerodram as zd
S = os.environ['S']; m = zd.Model(S + '/t/oss/gpt-oss-20b.zdram', None, 0, int(2e9)); zd.power('auto'); a = np.load(sys.argv[1]); np.seterr(all='ignore'); every = int(os.environ.get('EVERY', 3))
def logs(h): x = m.scores(h).astype('f8'); x -= x.max(1, keepdims=True); return x - np.log(np.exp(x).sum(1, keepdims=True))
B = [np.load(p) for p in sys.argv[2:]]; res = {p: {} for p in sys.argv[2:]}
for k in a.files:
    start = int(np.load(S + f'/t/draft/conv/{k}.npz')['prompt']) if k[0] == 'a' and k[1] == '-' else 8; rows = np.arange(start, len(a[k]), every)
    for i in range(0, len(rows), 24):
        r = rows[i:i + 24]; p = logs(a[k][r])
        for name, b in zip(sys.argv[2:], B): q = logs(b[k][r]); res[name].setdefault('answers' if k[:2] == 'a-' else 'chats', []).append(np.stack([(np.exp(p) * (p - q)).sum(1), p.argmax(1) == q.argmax(1)]))
for name in sys.argv[2:]:
    print(f'{os.path.basename(name):14s}', '  '.join(f'{g}: {x.shape[1]} places, divergence {x[0].mean():.5f} (median {np.median(x[0]):.5f}), same first word {x[1].mean():.3f}' for g, x in ((g, np.concatenate(v, 1)) for g, v in res[name].items())), flush=True)
