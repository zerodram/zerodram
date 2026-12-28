"""How large are the scaled inputs, and what would a limit cost?"""
import os
import sys; sys.argv = sys.argv[:1] + ['1', 'x']; sys.path[:0] = [os.environ['S'] + '/t/eye/work']
from pack3 import *
STEP = 1e-5
for l in (0, 6, 13, 20, 26):
    for k in ('attn.qkv', 'attn.proj', 'mlp.linear_fc1', 'mlp.linear_fc2'):
        name = f'blocks.{l}.{k}'; M = np.load(W + 'work/mom/' + name + '.npz'); w = T(name + '.weight').T.astype('f8'); C, m, sy, most = M['C'].astype('f8'), M['m'].astype('f8'), M['sy'], M['most'].astype('f8'); imp = (Z[name + '|out'] ** 2).astype('f8'); K, N = w.shape
        c = .5 / np.sqrt(np.maximum(imp, 1e-4 * imp.mean())); cap = .3 * sy; cap = np.minimum(cap, .3) if name.endswith('fc1') else cap; c = np.minimum(c, cap / (STEP * 2 * KAPPA * math.sqrt(K))); Dw = float((imp * (c * STEP * 2 * KAPPA) ** 2).sum() * K); A = factor(C).diagonal().astype('f8'); sig = np.sqrt(C.diagonal() + m * m); big = np.abs(m) + most
        P = (w * w) @ imp; o = []
        for L in [1e9] + list(np.geomspace(300, 3, 14)):
            a = np.minimum(A, L / big); r = (a * big).max(); o.append((L, 2 * r * r * (P / a ** 2).sum() / 255 ** 2 / 12, np.log2(A / a).mean()))
        b = min(o, key=lambda t: t[1] + 2 * math.log(2) * Dw * t[2]); s = np.sort(A * sig); g = np.sort(A * big)
        print(f'{name:28s} rms {np.sqrt((s ** 2).mean()):6.2f} median {s[K // 2]:5.2f} top {s[-1]:6.1f} {s[-5]:6.1f} {s[-20]:6.1f} | most {g[-1]:7.1f} {g[-20]:6.1f} | weights {Dw:.2e} codes {o[0][1]:.2e} -> limit {b[0]:.0f}: codes {b[1]:.2e}, +{b[2]:.3f} bits', flush=True)
