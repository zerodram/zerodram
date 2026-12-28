"""tail3.py: samples the engine while 2000 tokens are read after 4800"""
import os, subprocess, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; z = np.load(S + '/t/dna/texts.npz'); names = list(z.keys())
first = [int(i) for i in z[names[0]]][:3000]; more = [int(i) for i in np.concatenate([z[k] for k in names[1:]])]
zd.power('auto')
with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 10, 64, int(8.59e9)) as m, m.session(20000) as s:
    time.sleep(2); s.append(first); at = 0
    for n in (1000, 800): s.append(more[at:at + n]); at += n + 3000
    p = subprocess.Popen(['/usr/bin/sample', str(os.getpid()), '8', '5', '-file', S + '/t/mega/sample.txt'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(.6)
    for n in (2000, 2000): t = time.time(); s.append(more[at:at + n]); print(n, round((time.time() - t) * 1e3), 'ms', flush=True); at += n + 3000
    p.wait()
