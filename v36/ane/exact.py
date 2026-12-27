import os, subprocess, sys, numpy as np, zerodram as zd
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
m = zd.Model(P, 4, 16, 3 * 10**9)
rng = np.random.default_rng(1)
def digits(l, i, k, n):
    o = np.empty((n // 32, k // 4, 32, 4), 'i2')
    assert not m.dll.zd_unfold(m.h, l, i, o.ctypes.data)
    return o.transpose(1, 3, 0, 2).reshape(k, n).astype('f4')
for l, i, k, n in ((0, 3, 2048, 12352), (20, 3, 2048, 12352), (20, 4, 4096, 2048), (20, 7, 2048, 288)):
    W = digits(l, i, k, n)[:2048, :4096]
    W = np.pad(W, ((0, 0), (0, 4096 - W.shape[1])))
    W /= np.sqrt((W**2).mean(0, keepdims=True)) + 1e-9   # columns of size 1
    X = rng.standard_normal((1024, 2048)).astype('f4')
    X[:, rng.integers(2048, size=6)] *= 30               # some large inputs, as real ones have
    W, X = W.astype('f2'), X.astype('f2')
    X.tofile('d/x.bin'); W.tofile('d/w.bin')
    want = X.astype('f8') @ W.astype('f8')
    for unit in ('3', '1', '0'):
        subprocess.run(['./exact', 'd/1_1024_2048_4096.mlpackage', 'd/x.bin', 'd/w.bin', 'd/y.bin', unit], check=True)
        y = np.fromfile('d/y.bin', 'f2').reshape(1024, 4096).astype('f8')
        on = want.std(0) > 0
        err = np.sqrt(((y - want)[:, on]**2).mean() / (want[:, on]**2).mean())
        print(l, i, {'3': 'neural engine', '1': 'GPU', '0': 'CPU'}[unit], 'relative error %.6f' % err, 'largest %.4f of %.1f' % (np.abs(y - want).max(), np.abs(want).max()), 'overflow', int((~np.isfinite(y)).sum()), flush=True)
