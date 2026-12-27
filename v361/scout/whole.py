"""Variants of the inputs of the predictor, with the right gates."""
import os, sys, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/big/next/python', S + '/t/mtpq']
import zerodram as zd, mtp
from mtp import t, sig, silu, unit, gate, attention, experts
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 4, 1, int(5e9)); D = 2048
order = np.load('order.npy'); back = np.argsort(order); w = np.fromfile('w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile('norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D); scale = (w / n0[:, order]).mean(0)
def head(y):
    x = np.ascontiguousarray(y[:, order] * 4 * scale, 'f4'); o = [m.select(x[a:a + 64], 4) for a in range(0, len(x), 64)]; return [np.concatenate(v) for v in zip(*o)]
def guess(E, H, way):
    e = unit(E) * (1 + t('pre_fc_norm_embedding.weight')) @ t('fc_embedding.weight').T
    u = unit(H.reshape(len(H), -1)).reshape(H.shape) if way != 'each branch' else unit(H)
    h = (u.reshape(len(H), -1) * (1 + t('pre_fc_norm_hidden.weight'))).reshape(H.shape) @ t('fc_hidden.weight').T
    h = h + e[:, None] * dict(half=.5, twice=2, quarter=.25).get(way, 1)
    if way == 'only first': h = h; 
    p = 'layers.0.'; x, w = gate(p + 'attn_hyper_connection.', h); h = h + attention(x)[:, None] * w[..., None]
    z, w = gate(p + 'mlp_hyper_connection.', h); o, i = experts(z); h = h + o[:, None] * w[..., None]
    return gate('hyper_connection_mixer.', h, False)[0]
total = {}
for name in ('foto', 'code', 'tabella', 'story', 'riassunto'):
    k = np.fromfile(f't-{name}.i32', 'i4'); P = len(np.fromfile(f'p-{name}.i32', 'i4')); H = np.fromfile(f's-{name}.f32', 'f4').reshape(-1, 4, D)[..., back]; E = np.fromfile(f'e-{name}.f32', 'f4').reshape(-1, D)[:, back]
    T = min(len(H), len(E), len(k)); H, E = H[:T], E[:T]; want = k[2:]; r = np.arange(len(want)) + 2 >= P + 1
    for way in ('as it is', 'each branch', 'half', 'twice') if name in ('foto', 'riassunto') else ('as it is',):
        ids, s = head(guess(E[1:], H[:-1], way)); g = ids[:len(want)]; q = np.exp(s - s.max(1, keepdims=True)); q = (q[:, 0] / q.sum(1))[:len(want)]
        print(f'{name:10} {way:12}: right {np.mean(g[r, 0] == want[r]):.3f}, among four {np.mean((g[r] == want[r][:, None]).any(1)):.3f}, mean chance {q[r].mean():.3f}', flush=True)
