import sys, numpy as np
src = open('logs.py').read().split('# reads by reason')[0]
exec(src)
size = np.fromfile('tr/table.f32', 'f4')[43 * 256:].reshape(43, 256)
def mb(i): return float(size[i // 257, i % 257]) if i % 257 < 256 else 14.
R = []; act = {}
for k, a, b, v, t in ev1:
    if k == 5: act[a] = (t, b)
    if k == 6 and a in act: s, w = act.pop(a); R.append((s, t, mb(a), w))
R = np.array(R)
over = np.array([np.maximum(0, np.minimum(R[:, 1], e) - np.maximum(R[:, 0], s)).sum() / (e - s) for s, e, _, _ in R])  # mean number in flight, itself included
speed = R[:, 2] / (1000 * (R[:, 1] - R[:, 0]))
for lo, hi in ((1, 1.1), (1.1, 1.3), (1.3, 1.6), (1.6, 1.9), (1.9, 2.01)):
    m = (over >= lo) & (over < hi)
    if m.any(): print('in flight %.1f-%.1f: %4d reads, speed of each %.2f GB/s, together %.2f' % (lo, hi, m.sum(), np.median(speed[m]), np.median((speed * over)[m])))
