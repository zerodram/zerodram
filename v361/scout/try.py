import os, sys, time, numpy as np
S = os.environ['S']; sys.path.insert(0, S + '/big/next/python')
import zerodram as zd, mtp
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 4, 1, int(5e9)); D = 2048
order = np.load('order.npy'); back = np.argsort(order)
w = np.fromfile('w.f32', 'f4').reshape(4, D); n = 1 + (np.fromfile('norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D)
scale = (w / n[:, order]).mean(0)
def head(y): # [T, D] in the original order -> the best tokens and their scores
    x = np.ascontiguousarray(y[:, order] * 4 * scale, 'f4'); o = [m.select(x[a:a + 64], 4) for a in range(0, len(x), 64)]; return [np.concatenate(v) for v in zip(*o)]
for name in sys.argv[1:]:
    t = np.fromfile(f't-{name}.i32', 'i4'); P = len(np.fromfile(f'p-{name}.i32', 'i4')); H = np.fromfile(f's-{name}.f32', 'f4').reshape(-1, 4, D)[..., back]; E = np.fromfile(f'e-{name}.f32', 'f4').reshape(-1, D)[:, back]
    T = min(len(H), len(E), len(t)); H, E = H[:T], E[:T]
    # what the model itself says after every token
    y, _ = mtp.gate('hyper_connection_mixer.', H, False) if False else (None, None)
    a = time.time(); g, h2 = mtp.guess(E[1:], H[:-1]); ids, s = head(g); b = time.time()
    # guess[i] is for token i + 2; answers begin at P
    want = t[2:]; got = ids[:len(want), 0]; r = np.arange(len(want)) + 2 >= P + 1
    print(f'{name:10} {T} tokens, right {np.mean(got[r] == want[r]):.3f} of {r.sum()}, in the question {np.mean(got[~r] == want[~r]):.3f}, among the first four {np.mean((ids[:len(want)][r] == want[r][:, None]).any(1)):.3f}, {b - a:.1f} s', flush=True)
    if name == sys.argv[1]: print(repr(m.decode(t[P + 20:P + 50].tolist())), '|', repr(m.decode(got[P + 18:P + 48].tolist())))
