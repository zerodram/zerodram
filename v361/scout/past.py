"""How much of the text before must the predictor have seen?"""
import os, sys, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/mtpq']
from chain import *
files = [('', n) for n in ('foto', 'code', 'tabella', 'story', 'riassunto')] + [(S + '/t/pred/cal/', n) for n in ('a-storia', 'a-js', 'a-math', 'a-mail', 'a-chim', 'a-plan')]
al = {}
for d, name in files:
    k = np.fromfile(f'{d}t-{name}.i32', 'i4'); P = len(np.fromfile(f'{d}p-{name}.i32', 'i4')); H = np.fromfile(f'{d}s-{name}.f32', 'f4').reshape(-1, 4, D)[..., back]; E = np.fromfile(f'{d}e-{name}.f32', 'f4').reshape(-1, D)[:, back]
    T = min(len(H), len(E), len(k)); H, E = H[:T], E[:T]; line = [f'{name:10}']
    for way in ('all', 'only the answer', 256, 128, 64, 32):
        a = P - 1 if way == 'only the answer' else 0; h = start(E[1 + a:], H[a:-1]); p = 'layers.0.'
        x, w1 = gate(p + 'attn_hyper_connection.', h); q, kk, v, g = parts(x); n = len(q); far = np.arange(n)[:, None] - np.arange(n); no = (far < 0) | (far >= (way if isinstance(way, int) else n)); out = np.empty((n, 16, 256), 'f4')
        for j in range(16):
            s = q[:, j] @ kk[:, j // 8].T / 16; s[no] = -np.inf; s = np.exp(s - s.max(-1, keepdims=True)); out[:, j] = s / s.sum(-1, keepdims=True) @ v[:, j // 8]
        h = h + ((out * sig(g)).reshape(n, -1) @ t('layers.0.self_attn.o_proj.weight').T)[:, None] * w1[..., None]
        z, w1 = gate(p + 'mlp_hyper_connection.', h); o, i = experts(z); h = h + o[:, None] * w1[..., None]
        ids, _ = head(gate('hyper_connection_mixer.', h, False)[0]); want = k[a + 2:]; r = np.arange(len(want)) + a + 2 >= P + 1; x = np.mean(ids[:len(want)][r, 0] == want[r]); al.setdefault(way, []).append(x); line.append(f'{way}: {x:.3f}')
    print('  '.join(line), flush=True)
print('mean  ' + '  '.join(f'{k}: {np.mean(v):.3f}' for k, v in al.items()))
