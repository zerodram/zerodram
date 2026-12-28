"""vary_oss.py GB ROWS "a,b" ...: real answers of gpt-oss once more; every 8 passes other values of zd_limits (if the build has them) and every round another number of rows.
Milliseconds of a pass by rows and variant, without what the experts from the disk cost (least absolute differences)"""
import ctypes, glob, os, sys, time, numpy as np, zerodram as zd
from zerodram.core import library
np.seterr(all='ignore'); import warnings; warnings.filterwarnings('ignore')
S = os.environ['S']; gb, R = float(sys.argv[1]), [int(x) for x in sys.argv[2].split(',')]; V = [[float(x) for x in v.split(',')] for v in sys.argv[3:]] or [[]]; EACH = 8
names = sorted(glob.glob(S + '/t/flare/states/*.npz')); rng = np.random.default_rng(int(os.environ.get('SEED', 1))); names = [names[i] for i in rng.permutation(len(names))]
m = zd.Model(os.environ.get('MODEL', S + '/t/oss/gpt-oss-20b.zdram'), 0, 64, int(gb * 1e9)); zd.power(os.environ.get('POWER', 'full'))
try: lim = (ctypes.c_float * 8).in_dll(library(), 'zd_limits')
except ValueError: lim = None
K = [(r, v) for v in range(len(V)) for r in R]; T = {k: [] for k in K}; X = {k: [] for k in K}; end = time.time() + float(os.environ.get('SECONDS', 60)); total = 0; first = time.time() + float(os.environ.get('WARM', 12))
for f in names:
    if time.time() > end: break
    ids = np.load(f)['ids'].tolist(); s = m.session(len(ids) + 8); P = min(len(ids) // 3, 60); s.append(ids[:P]); at = P; i = 0
    while at + max(R) <= len(ids) and time.time() < end:
        r, v = K[(total // EACH) % len(K)]
        if lim is not None and V[v]: lim[:len(V[v])] = V[v]
        a = m.stats()['experts_read']; t = time.perf_counter(); zd.run([(s, ids[at:at + r])]); d = time.perf_counter() - t; at += r; i += 1; total += 1
        if time.time() > first and i > 4 and total % EACH > 1: T[r, v].append(d * 1e3); X[r, v].append(m.stats()['experts_read'] - a)
    s.close()
A = np.concatenate([np.c_[np.eye(len(K))[[i] * len(T[k])], X[k]] for i, k in enumerate(K)]); Y = np.concatenate([T[k] for k in K]); w = np.ones(len(Y))
for _ in range(20): c = np.linalg.lstsq(A * w[:, None]**.5, Y * w**.5, rcond=None)[0]; e = np.abs(Y - A @ c); w = 1 / np.maximum(e, .3)
Q = np.linalg.inv((A * w[:, None]).T @ A); s2 = (w * (Y - A @ c)**2).sum() / len(Y)
for i, k in enumerate(K): t = np.array(T[k]); print(f'{gb} GB, {k[0]} rows, {V[k[1]]}: {len(t):3d} passes, mean {t.mean():6.2f} ms, {np.mean(X[k]):5.2f} experts read; with none {c[i]:6.2f} ± {(Q[i, i] * s2)**.5:.2f} ms', flush=True)
print(f'an expert from the disk: {c[-1]:.2f} ms')
