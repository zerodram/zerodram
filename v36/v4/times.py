import sys, numpy as np
src = open('logs.py').read().split('# reads by reason')[0]
exec(src)
size = np.fromfile('tr/table.f32', 'f4')[43 * 256:].reshape(43, 256)
def mb(i): return float(size[i // 257, i % 257]) if i % 257 < 256 else 14.
start = plan = None; Ta = []; Te = []; need = 0; gaps = []; busy = 0; last = None; active = {}; dur = []; area = 0; tot = 0; t0 = None; one = [0, 0]; two = [0, 0]; none = 0; prev = ev1[0][4]
for k, a, b, v, t in ev1:
    c = len(active); dt = t - prev; prev = t
    if c == 0: none += dt
    elif c == 1: one[0] += dt
    else: two[0] += dt
    if k == 5: active[a] = t
    if k == 6 and a in active:
        d = t - active.pop(a); dur.append((d * 1000, mb(a), b & 15)); tot += mb(a)
    if k == 2: start = t; need = 0
    if k == 7: plan = t; Ta.append((a, 1000 * (t - start)))
    if k == 3: need += 1
    if k == 4 and plan: Te.append((a, 1000 * (t - plan), need))
Ta = np.array(Ta); Te = np.array(Te); d = np.array(dur)
print('attention ms', Ta[:, 1].mean().round(2), 'median', np.median(Ta[:, 1]).round(2))
for q in range(7): 
    m = Te[:, 2] == q
    if m.any(): print('experts phase with', q, 'needed reads: ms', Te[m, 1].mean().round(2), 'median', np.median(Te[m, 1]).round(2), 'n', m.sum())
T = ev1[-1][4] - ev1[0][4]
print('time with 0/1/2 reads: %.0f %.0f %.0f ms per token' % (1000 * none / n, 1000 * one[0] / n, 1000 * two[0] / n), 'MB per token %.0f' % (tot / n), 'GB/s while busy %.2f' % (tot / 1e3 / (T - none)))
print('duration of a read ms: median %.1f mean %.1f, MB/ms of a read %.2f' % (np.median(d[:, 0]), d[:, 0].mean(), (d[:, 1].sum() / d[:, 0].sum())))
