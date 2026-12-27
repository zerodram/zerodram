"""long.py N: checksum of the state after N tokens of the document and some single ones, with the processor alone."""
import sys, os, hashlib, numpy as np, zerodram as zd, time
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
n = int(sys.argv[1]); h = hashlib.sha256()
with zd.Model(P, 0, 16, 8590 * 10**6) as m:
    ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
    s = m.session(n + 64); t = time.time(); at = 0
    for c in (n, 1, 1, 2, 5, 1, 1, 1, 1, 3, 1):
        x = np.array(s.append(ids[at:at + c]), np.float32); at += c; h.update(x.tobytes())
    print(h.hexdigest()[:16], '%.1f s' % (time.time() - t))
