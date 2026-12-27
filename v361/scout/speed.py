import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/big/next/python', S + '/t/pred']
from data import *
import zerodram as zd
name = sys.argv[1]; m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', memory=int(4e9)); s = m.scout(name + '.zdram')
H, V, k, P = text(*ANSWERS[1]); H = H.reshape(-1, 8192)
for power in ('full', 'cool'):
    zd.power(power)
    for rows in (1, 2):
        a = s.session(4096); t = []; u = []
        for i in range(0, 300, rows):
            t0 = time.perf_counter(); x = zd.run([(a, k[1 + i:1 + i + rows])], [H[i:i + rows]])[0]; t1 = time.perf_counter(); s.select(x[-1:], 8); t2 = time.perf_counter(); t.append(t1 - t0); u.append(t2 - t1)
        t, u = np.array(t[20:]) * 1e3, np.array(u[20:]) * 1e3
        print(power, 'rows', rows, 'pass ms', np.median(t).round(3), t.mean().round(3), 'select ms', np.median(u).round(3), u.mean().round(3), flush=True)
    b = m.session(4096); b.append(k[:64]); u = []
    x = b.append(k[64:65])
    for i in range(60): t0 = time.perf_counter(); m.select(x[None], 8); u.append(time.perf_counter() - t0)
    print(power, 'select of the model ms', np.median(np.array(u) * 1e3).round(3))
