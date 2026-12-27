# digest.py MODEL N [GB]: the digest of all states after a text that the neural engine has read
import sys, os, time, hashlib, numpy as np
import zerodram as zd
from zerodram import core
model, n = sys.argv[1], int(sys.argv[2]); gb = float(sys.argv[3]) if len(sys.argv) > 3 else 0
zd.power('full')
m = zd.Model(model, 0, 64, int(gb * 1e9))
r = np.random.default_rng(5)
text = open('/private/tmp/claude-501/s/054643510231/scratchpad/t/read/pdf.txt').read()
ids = m.encode(text, False)[:n]
s = m.session(n + 64); t = time.time(); h = s.append(ids); t = time.time() - t
h2 = s.append(ids[:3])
print(os.environ['ZERODRAM_LIBRARY'].split('/')[-3:-1], n, f'{t:.2f} s', hashlib.sha256(np.asarray(h).tobytes() + np.asarray(h2).tobytes()).hexdigest()[:12], m.stats().get('neural'))
