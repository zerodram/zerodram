import os, sys, time, warnings, numpy as np
warnings.filterwarnings('ignore'); S = os.environ['S']; sys.path.insert(0, S + '/big/next/python')
import zerodram as zd, mtp
from mtp import t, sig, silu
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 6, 1, int(5e9)); D = 2048
order = np.load('order.npy'); back = np.argsort(order); w = np.fromfile('w.f32', 'f4').reshape(4, D); n = 1 + (np.fromfile('norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D); scale = (w / n[:, order]).mean(0)
names = 'foto code tabella story riassunto'.split(); data = {}
for k in names:
    x = np.fromfile(f't-{k}.i32', 'i4'); data[k] = (x, len(np.fromfile(f'p-{k}.i32', 'i4')), np.fromfile(f's-{k}.f32', 'f4').reshape(-1, 4, D)[..., back], np.fromfile(f'e-{k}.f32', 'f4').reshape(-1, D)[:, back])
used = np.zeros(256)
def experts(z, top=8, only=None, shared=True):
    p = 'layers.0.mlp.'; s = z @ t(p + 'gate.weight').T
    if only is not None: s[:, ~only] = -1e9
    out = np.zeros_like(z); i = np.argsort(-s, 1)[:, :max(top, 1)]
    if top:
        w = np.take_along_axis(s, i, 1); w = np.exp(w - w.max(1, keepdims=True)); w /= w.sum(1, keepdims=True)
        for e in np.unique(i):
            r, c = np.nonzero(i == e); used[e] += len(r); G, O = weights(int(e)); y = z[r] @ G.T; out[r] += (silu(y[:, :512]) * y[:, 512:]) @ O.T * w[r, c][:, None]
    if shared:
        q = p + 'shared_expert'; y = silu(z @ t(q + '.gate_proj.weight').T) * (z @ t(q + '.up_proj.weight').T) @ t(q + '.down_proj.weight').T; out = out + y * sig(z @ t(q + '_gate.weight').T)
    return out, i
weights = lambda e: (t('layers.0.mlp.experts.gate_up_proj', e), t('layers.0.mlp.experts.down_proj', e))
def trial(tag, **k):
    mtp.experts = lambda z: experts(z, **k); r = []; a = time.time()
    for name in names:
        x, P, H, E = data[name]; g, _ = mtp.guess(E[1:], H[:-1]); g = g[P - 1:]; ids, _ = m.select(np.ascontiguousarray(g[:, order] * 4 * scale, 'f4')[:256], 1) if len(g) <= 256 else tuple(np.concatenate(v) for v in zip(*[m.select(np.ascontiguousarray(g[a:a + 128][:, order] * 4 * scale, 'f4'), 1) for a in range(0, len(g), 128)]))
        n = min(len(ids), len(x) - P - 1); r.append((ids[:n, 0] == x[P + 1:P + 1 + n]).mean())
    print(f'{tag:34}', ' '.join(f'{v:.3f}' for v in r), 'mean', round(np.mean(r), 4), f'{time.time() - a:.0f} s', flush=True)
if __name__ == '__main__':
    trial('all'); u = used.copy(); np.save('used.npy', u); o = np.sort(u)[::-1].cumsum() / u.sum(); print('share of the choices of the most used 16, 32, 64, 128:', [round(o[i - 1], 3) for i in (16, 32, 64, 128)])
    for top in (4, 2, 1, 0): trial(f'top {top}', top=top)
    trial('without the shared one', shared=False)
    for N in (128, 64, 32):
        only = np.zeros(256, bool); only[np.argsort(-u)[:N]] = True; trial(f'only the {N} most used', only=only)
