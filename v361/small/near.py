"""near.py MODEL MEMORY N K: K texts of N tokens read by the processor alone (F=0) or with the engine (F=64); the scores after them and after 12 more tokens go to a file"""
import sys, os, time, numpy as np, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
n, k = int(sys.argv[3]), int(sys.argv[4]); f = int(os.environ.get('F', 64))
zd.power('full')
with zd.Model(sys.argv[1], 8, f, int(float(sys.argv[2]))) as m:
    ids = m.encode(open(S + '/t/read/pdf.txt').read(), False).tolist()
    out = []
    for i in range(k):
        part = ids[i * (len(ids) - n - 20) // k:][:n + 12]
        with m.session(n + 64) as s:
            out.append(np.asarray(m.scores(s.append(part[:n]))))
            for t in part[n:]: out.append(np.asarray(m.scores(s.append([t]))))
    np.save(S + f'/t/small/near-{os.environ.get("NAME", f)}.npy', np.array(out, 'f'))
    print('helped', m.stats()['neural'])
