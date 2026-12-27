"""auto.py TOKENS neural|processor [full|auto|cool]: the document, with the temperature and the energy."""
import os, sys, time, threading, subprocess, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
F = 16 + (64 if sys.argv[2] == 'neural' else 0)
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
n, mode = int(sys.argv[1]), sys.argv[3] if len(sys.argv) > 3 else 'auto'
zd.power(mode)
m = zd.Model(P, 0, F, 8590 * 10**6)
ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
m.session(64).append(ids[:8])
hot, stop = [], False
def look():
    while not stop:
        hot.append(float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])); time.sleep(2)
w = threading.Thread(target=look); w.start()
with m.session(n + 8) as s:
    t = time.time(); s.append(ids[:n]); t = time.time() - t
stop = True; w.join()
print(mode, sys.argv[2], n, 'tokens in %.2f s, %.0f per second' % (t, n / t), 'hottest sensor:', ' '.join('%.0f' % h for h in hot))
del m
