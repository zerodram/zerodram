import os, sys, time, numpy as np, zerodram as zd
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
D, four, rank = 2048, 8192, 256
m = zd.Model(P, 4, 16, 3 * 10**9)
V = 32 * 128
def shapes(looks):
    return {1: (four, 288), 2: (rank, four), 3: (D, None), 4: (None, D), 5: (four, 288), 6: (rank, four), 7: (D, 288)}
flows = 2 * (16 + 32) * 128 + 2 * 32
for l in (0, 3, 20):
    look = l % 4 == 3
    for i, (k, n) in shapes(look).items():
        if i == 3: n = flows if not look else None
        if i == 4: k = V if not look else None
        if k is None or n is None: continue
        o = np.empty((n // 32, k // 4, 32, 4), 'i2')
        r = m.dll.zd_unfold(m.h, l, i, o.ctypes.data)
        if r: print(l, i, zd.core.last_error()); continue
        q = o.transpose(1, 3, 0, 2).reshape(k, n)
        a = np.abs(q)
        top = a.max(0)
        print(l, i, (k, n), 'rms %.2f max %d' % (np.sqrt((q.astype('f4')**2).mean()), top.max()), 'columns >127: %.4f' % (top > 127).mean(), 'numbers >127: %.6f' % (a > 127).mean(), '>7: %.4f' % (a > 7).mean(), 'zero %.3f' % (q == 0).mean(), flush=True)
