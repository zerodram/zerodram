"""after.py: the memory of the process before, right after and some time after a long text."""
import os, sys, time, zerodram as zd
sys.path.insert(0, '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/bench')
from common import usage
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
P = os.environ.get('MODEL') or os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
n, limit = int(sys.argv[1]), int(os.environ.get('MEMORY', '8590'))
m = zd.Model(P, 0, 16 + 64, limit * 10**6)
ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
look = lambda what: print('%-28s now %.0f MB, most %.0f MB, limit %d; held %.0f' % (what, usage(os.getpid())['memory'] / 1e6, usage(os.getpid())['peak'] / 1e6, limit, m.stats()['weights_held'] / 1e6), flush=True)
look('open')
with m.session(4000) as s:
    s.append(ids[:1500]); look('1500 tokens, processor')
    for i in range(1500, 1500 + int(os.environ.get('FILL', '900')), 300): s.append(ids[i:i + 300])
    look('%d tokens, processor' % (i + 300))
with m.session(n + 400) as s:
    t = time.time(); s.append(ids[:n]); t = time.time() - t; look('%d tokens in %.1f s' % (n, t))
    for i in ids[n:n + 100]: s.append([i])
    look('100 more')
look('closed'); time.sleep(3); look('later')
print('footprint by kind:', flush=True)
import subprocess
t = subprocess.run(['vmmap', '--summary', str(os.getpid())], capture_output=True, text=True).stdout.splitlines()
on = False
for l in t:
    if l.startswith('REGION TYPE') or 'Physical footprint' in l: on = True
    if on and any(c.isdigit() for c in l):
        f = l.split()
        if any(x.endswith('M') or x.endswith('G') for x in f): print(l[:110])
