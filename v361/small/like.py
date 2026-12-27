"""like.py MODEL MEMORY N.. : reads these lengths one after the other (a negative one: writes so many tokens), as the app does"""
import sys, time, os, subprocess, warnings, zerodram as zd
warnings.filterwarnings('ignore')
import ctypes
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
zd.power(os.environ.get('P', 'auto'))
lib = ctypes.CDLL(S + '/t/small/energy.dylib')
def energy():
    v = (ctypes.c_double * 4)(); lib.energy(v); return list(v)
def used(a, t):
    b = energy(); return f'{b[0] - a[0]:5.1f} J = {(b[0] - a[0]) / t:4.1f} W ({(b[1] - a[1]) / max(1e-9, b[0] - a[0]) * 100:.0f} % fast cores), threads busy {(b[2] - a[2]) / t:.1f} (fast {(b[3] - a[3]) / t:.1f})'
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
with zd.Model(sys.argv[1], int(os.environ.get('T', 8)), int(os.environ.get('F', 64)), int(float(sys.argv[2]))) as m:
    ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
    time.sleep(float(os.environ.get('W', 1.5)))
    s = m.session(200000); at = 0
    count = lambda: m.stats()['experts_read']
    for n in map(int, sys.argv[3:]):
        a, t, e = count(), time.time(), energy()
        if n > 0:
            h = s.append(ids[at:at + n]); at += n
            print(f'read {n}: {time.time() - t:5.2f} s, {count() - a} experts  {used(e, time.time() - t)}  {heat()} C', flush=True)
            continue
        for k in range(-n):
            h = s.append([int(m.select(h, 1)[0][0])])
            if k % 50 == 49:
                print(f'  wrote 50: {50 / (time.time() - t):5.1f}/s, {count() - a} experts  {used(e, time.time() - t)}  {heat()} C', flush=True)
                a, t, e = count(), time.time(), energy()
