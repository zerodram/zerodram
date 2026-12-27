"""rows.py MODEL MEMORY K..: what a pass with K new tokens of one conversation costs, after a warm-up, in a real text. env T threads, P power, N passes, TEXT"""
import sys, time, os, subprocess, warnings, numpy as np, zerodram as zd, ctypes
warnings.filterwarnings('ignore')
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
zd.power(os.environ.get('P', 'full')); lib = ctypes.CDLL(S + '/t/small/energy.dylib')
def energy():
    v = (ctypes.c_double * 4)(); lib.energy(v); return list(v)
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
z = np.load(S + '/t/dna/texts.npz'); N = int(os.environ.get('N', 40))
with zd.Model(sys.argv[1], int(os.environ.get('T', 8)), int(os.environ.get('F', 64)), int(float(sys.argv[2]))) as m:
    ids = [int(i) for i in np.concatenate([z[k] for k in os.environ.get('TEXT', 'it3,it1').split(',')])]
    time.sleep(1.5); s = m.session(4000); s.append(ids[:300]); at = 300
    for i in ids[at:at + 60]: s.append([i])
    at += 60; count = lambda: m.stats()['experts_read']; rows = {}
    ks = list(map(int, sys.argv[3:]))
    for rnd in range(3):
        for k in ks:
            a, t, e = count(), time.time(), energy()
            for _ in range(N // 3): s.append(ids[at:at + k]); at += k
            t = time.time() - t; b = energy(); r = rows.setdefault(k, [0, 0, 0, 0]); r[0] += t; r[1] += b[0] - e[0]; r[2] += count() - a; r[3] += N // 3
    base = rows[ks[0]]
    for k, (t, j, x, n) in rows.items(): print(f'{k} rows: {t / n * 1e3:6.1f} ms per pass = {t / n / (base[0] / base[3]):.2f} times one, {j / n:5.2f} J per pass, {j / n / k:5.2f} J per token if all are right, {x / n:.1f} experts read; {k * n / t:.1f} tokens/s', flush=True)
    print(heat(), 'C')
