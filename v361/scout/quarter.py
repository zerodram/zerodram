"""Does the gate of the predictor take the mean of the branches, as that of the model does, or their sum?"""
import os, sys, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/big/next/python', S + '/t/mtpq']
import zerodram as zd, mtp
from mtp import t, sig, silu, unit
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 4, 1, int(5e9)); D = 2048
order = np.load('order.npy'); back = np.argsort(order); w = np.fromfile('w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile('norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D); scale = (w / n0[:, order]).mean(0)
def head(y):
    x = np.ascontiguousarray(y[:, order] * 4 * scale, 'f4'); o = [m.select(x[a:a + 64], 4) for a in range(0, len(x), 64)]; return [np.concatenate(v) for v in zip(*o)]
def gate(by):
    def f(p, H, shares=True):
        n = unit(H).reshape(len(H), -1) * (1 + t(p + 'hc_norm.weight'))
        x = silu(n @ t(p + 'input_mix_weight_down.weight').T * by) @ t(p + 'input_mix_weight_up.weight').T
        return (n * sig(x)).reshape(H.shape).mean(1), 2 * sig(n @ t(p + 'block_inject_weight.weight').T * by) if shares else None
    return f
for name in ('foto', 'code', 'riassunto'):
    k = np.fromfile(f't-{name}.i32', 'i4'); P = len(np.fromfile(f'p-{name}.i32', 'i4')); H = np.fromfile(f's-{name}.f32', 'f4').reshape(-1, 4, D)[..., back]; E = np.fromfile(f'e-{name}.f32', 'f4').reshape(-1, D)[:, back]
    T = min(len(H), len(E), len(k)); H, E = H[:T], E[:T]; want = k[2:]; r = np.arange(len(want)) + 2 >= P + 1
    for by in (1, .5, .25):
        mtp.gate = gate(by); ids, s = head(mtp.guess(E[1:], H[:-1])[0]); g = ids[:len(want)]; q = np.exp(s - s.max(1, keepdims=True)); q = (q[:, 0] / q.sum(1))[:len(want)]
        print(f'{name:10} times {by}: right {np.mean(g[r, 0] == want[r]):.3f}, among four {np.mean((g[r] == want[r][:, None]).any(1)):.3f}, mean chance {q[r].mean():.3f}', flush=True)
