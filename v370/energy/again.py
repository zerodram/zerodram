"""again.py T FIX ROWS SECONDS: the same 60 tokens again and again, so that all of their experts are in memory"""
import os, subprocess, sys, time, numpy as np
S = os.environ['S']; T, fix, w = sys.argv[1:4]; seconds = float(sys.argv[4])
if fix != '-': os.environ['FIX'] = fix
import zerodram as zd
w = int(w); ids = [int(i) for i in np.load(S + '/t/dna/texts.npz')['it3']]; zd.power('auto' if fix != '-' else 'full')
with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', int(T), 0, int(8.59e9)) as m:
    s = m.session(4096); s.append(ids[:300]); t0 = time.time(); A = []; B = []
    while time.time() - t0 < seconds:
        f = s.fork()
        for i in range(0, 60 // w * w, w):
            t = time.time(); h = f.append(ids[300 + i:300 + i + w]) if w == 1 else zd.run([(f, ids[300 + i:300 + i + w])])[0][-1]; u = time.time(); m.select(h, 1); A.append(u - t); B.append(time.time() - u)
        f.close()
    k = len(A) // 2; print('threads %s step %s rows %d: median %.2f ms, mean %.2f, word %.2f; %s' % (T, fix, w, 1e3 * np.median(A[k:]), 1e3 * np.mean(A[k:]), 1e3 * np.median(B[k:]), subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.strip()), flush=True)
