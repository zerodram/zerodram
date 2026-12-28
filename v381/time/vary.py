"""vary.py ROWS "a,b,c" "a,b,c" ...: real answers of Qwen4 once more; every 16 passes other values of zd_limits. Milliseconds of a pass and reads per variant"""
import ctypes, glob, os, sys, time, numpy as np, zerodram as zd
from zerodram.core import library
joules = ctypes.CDLL(os.environ['S'] + '/t/gap/joules.dylib').joules; joules.restype = ctypes.c_double
S = os.environ['S']; R = int(sys.argv[1]); V = [[float(x) for x in v.split(',')] for v in sys.argv[2:]]; names = sorted(glob.glob(S + '/t/again/own/t-*.i32')); rng = np.random.default_rng(int(os.environ.get('SEED', 1))); names = [names[i] for i in rng.permutation(len(names))]
m = zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 0, 64, int(8.59e9)); zd.power(os.environ.get('POWER', 'full')); lim = (ctypes.c_float * 8).in_dll(library(), 'zd_limits'); T = [[] for _ in V]; reads = [[] for _ in V]; J = [[] for _ in V]; J0 = None; end = time.time() + float(os.environ.get('SECONDS', 40)); total = 0; EACH = 16
for k, f in enumerate(names):
    if time.time() > end: break
    ids = np.fromfile(f, 'i4').tolist(); P = np.fromfile(f.replace('/t-', '/p-'), 'i4').size; s = m.session(len(ids) + 8); s.append(ids[:P]); at = P; i = 0
    while at + R <= len(ids) and time.time() < end:
        v = (total // EACH) % len(V); lim[:len(V[v])] = V[v]; q = m.stats(); a = q['experts_read']; t = time.perf_counter(); zd.run([(s, ids[at:at + R])]); d = time.perf_counter() - t; at += R; i += 1; total += 1
        if total > int(os.environ.get('SKIP', 200)) and i > 4 and total % EACH > 2: T[v].append(d * 1e3); reads[v].append(m.stats()['experts_read'] - a)
        if total % EACH == 0:
            e = 1e3 * joules()
            if J0 is not None and total > int(os.environ.get('SKIP', 200)): J[v].append((e - J0) / EACH)
            J0 = e
    s.close(); J0 = None
# The experts from the disk make most of the noise: what they cost is the same for all variants
X = np.concatenate([np.c_[np.eye(len(V))[[i] * len(t)], r] for i, (t, r) in enumerate(zip(T, reads))]); Y = np.concatenate([np.array(t) for t in T]); w = np.ones(len(Y))
for _ in range(20): c = np.linalg.lstsq(X * w[:, None]**.5, Y * w**.5, rcond=None)[0]; e = np.abs(Y - X @ c); w = 1 / np.maximum(e, .3)
Q = np.linalg.inv((X * w[:, None]).T @ X); s2 = (w * (Y - X @ c)**2).sum() / len(Y)
for i, (v, t, r, j) in enumerate(zip(V, T, reads, J)): t = np.array(t); print(f'{R} rows, limits {v}: {len(t)} passes, mean {t.mean():6.2f} ms (± {t.std() / len(t)**.5:.2f}), {np.mean(r):5.2f} experts read; with none {c[i]:6.2f} ± {(Q[i, i] * s2)**.5:.2f} ms, {np.mean(j):.0f} ± {np.std(j)/max(1,len(j))**.5:.0f} mJ', flush=True)
print(f'an expert from the disk: {c[-1]:.2f} ms')
