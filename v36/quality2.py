"""quality2.py: the comparison without the last row, which the measuring library leaves empty. Writes $S/t/raw/quality.json."""
import json, os, sys, warnings, numpy as np
warnings.filterwarnings('ignore'); S = '/private/tmp/claude-501/s/054643510231/scratchpad'
import zerodram as zd
M = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/'); N = 2560; out = {}
soft = lambda s: (lambda q: q - np.log(np.exp(q).sum(1, keepdims=True)))(s.astype('d') - s.max(1, keepdims=True))
def compare(m, tag, text, ways, base, name):
    ids = m.encode(open(text).read())[:N + 1]; at = np.arange(7, N, 8)[:-1]; nxt = np.asarray(ids)[at + 1]; r = np.arange(len(at))
    p = np.concatenate([soft(base(a, min(a + 32, len(at)))) for a in range(0, len(at), 32)]); out[name] = {'exact': dict(kl=0, same=1, loss=-p[r, nxt].mean())}
    for w in ways:
        h = np.fromfile(f'{S}/t/ane/many-{tag}{w}{N}.bin', 'f4').reshape(N // 8, -1)[:-1]; assert (np.abs(h).max(1) > 0).all()
        q = np.concatenate([soft(m.scores(np.ascontiguousarray(h[a:a + 32]))) for a in range(0, len(at), 32)]); k = (np.exp(p) * (p - q)).sum(1)
        out[name][w] = dict(kl=k.mean(), median=np.median(k), same=(p.argmax(1) == q.argmax(1)).mean(), loss=-q[r, nxt].mean(), places=len(at))
    print(name, {w: {a: round(float(b), 4) for a, b in v.items()} for w, v in out[name].items()}, flush=True)
with zd.Model(M + 'qwen4-35b.zdram', 4, 0, 1) as m:
    for l in 'en', 'it':
        e = np.fromfile(f'{S}/t/ane/many-{l}-exact{N}.bin', 'f4').reshape(N // 8, -1)
        compare(m, l + '-', f'{S}/t/read/public.{l}.txt', ('neural', 'processor'), lambda a, b: m.scores(np.ascontiguousarray(e[a:b])), 'qwen4 ' + l)
if len(sys.argv) > 1:
    sys.path.insert(0, S + '/big/oss/large'); import gptoss as G
    o = G.Original(G.Weights(S + '/t/hf/oss')); want = np.load(f'{S}/t/oss/long-oss-en-{N}.npy')
    with zd.Model(M + 'gpt-oss-20b.zdram', 4, 0, 1) as m: compare(m, 'oss-en-', f'{S}/t/read/public.en.txt', ('neural', 'processor'), lambda a, b: o.scores(want[a:b]), 'gpt-oss en')
json.dump(out, open(S + '/t/raw/quality.json', 'w'), indent=1)
