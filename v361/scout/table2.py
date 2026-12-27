import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/pred', S + '/t/zl4', S + '/big/next/python']
from convert import *
os.chdir(S + '/t/pred'); z = np.load('states.npz'); s = np.load('stats-0.npz'); ids = np.load('ids.npy'); head = np.load('head.npy').astype('f4'); often = np.load('often.npy')
y = z['train']; N = float(s['N']); C = (y.T @ y / len(y)).astype('f4')
P = z['P']; T = [(z[f'y{i}'], z[f'k{i}']) for i in range(5)]
def right(table, back=None):
    out = []
    for (a, k), p in zip(T, P):
        want = k[2:]; r = np.arange(len(want)) + 2 >= p + 1; q = (a @ table.T).argmax(1); q = ids[q if back is None else back[q]]
        out.append(np.mean((q[:len(want)] == want)[r]))
    return np.array(out)
print('original', right(head).mean().round(4))
def make(step, floor=2e-6, damp=.1, share=.2, lam=.5):
    imp = (s['p'] / N + share * often + floor).astype('f4'); U = factor(C, damp)[0]; d = U.diagonal()
    order = np.argsort(((head / d)**2).sum(1) * imp, kind='stable'); c = (.5 / np.sqrt(imp))[order]; W = head[order].T.copy()
    c = np.maximum(c, (np.abs(W) / (step * d)[:, None]).sum(0) * (4 * 255 / 2**31 / .95)); a = np.maximum(step * d, (np.abs(W) / c).max(1) / 3800)
    import convert; convert.LAM = lam
    m = Matrix(W, U, a, c); small = np.empty_like(head); small[order] = m.w().T
    e = y[::7]; p = e @ head.T; q = e @ small.T; err = np.sqrt((((p - q)**2) * imp).sum(1).mean() / ((p**2) * imp).sum(1).mean())
    r = right(small); print(f'step {step:.1e} floor {floor:.0e} damp {damp} share {share}: {m.bytes / 1e6:.1f} MB = {m.bytes * 8 / head.size:.2f} bits, right {r.mean():.4f}', r.round(3), f'error {err:.4f}', round(time.time() - t0, 1), flush=True)
    return m, order
if __name__ == '__main__':
    t0 = time.time()
    for a in sys.argv[1:]: make(**{k: float(v) for k, v in (x.split('=') for x in a.split(','))})
