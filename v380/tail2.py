"""tail2.py GB [N...]: n tokens of a new text after 3000 of another one: time, experts that came from the disk"""
import os, subprocess, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; z = np.load(S + '/t/dna/texts.npz'); names = list(z.keys())
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
N = [int(x) for x in sys.argv[2:]] or [20, 60, 120, 250, 500, 1000, 2000]
first = [int(i) for i in z[names[0]]][:3000]; more = np.concatenate([z[k] for k in names[1:]]).tolist()
zd.power('auto')
with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 10, 64, int(float(sys.argv[1]) * 1e9)) as m, m.session(20000) as s:
    time.sleep(2); s.append(first); at = 0
    for n in N:
        a = m.stats(); t = time.time(); h = s.append([int(i) for i in more[at:at + n]]); t = time.time() - t; b = m.stats(); at += n + 3000
        g = lambda k: (b[k] - a[k]) if isinstance(b, dict) else getattr(b, k) - getattr(a, k)
        keys = [k for k in (b if isinstance(b, dict) else b._fields) if 'read' in k or 'wait' in k or 'expert' in k]
        print(f'{n:5} tokens {t * 1e3:7.0f} ms  {heat()} C ', {k: round(g(k), 3) if isinstance(g(k), float) else g(k) for k in keys}, flush=True); time.sleep(1.5)
