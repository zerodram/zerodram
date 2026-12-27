import sys, os, json, subprocess, tempfile, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path.insert(0, S + '/big/next/tests')
os.environ.setdefault('ZERODRAM_CACHE', S + '/t/small/cache')
import hybrids, zerodram as zd
from test_deep import text
from test_program import TEXT, PROGRAM
np.seterr(all='ignore')
d = tempfile.mkdtemp(dir=S + '/t/pred')
a, b = d + '/m.zdram', d + '/m.scout'
m = hybrids.hybrid(a, idle=True, seed=6, calm=True, text=text(6), grams=0)
s = hybrids.scout(b, a, m, idle=True, vocab=1024, seed=6, calm=True)
for i, q in enumerate(TEXT):
    for t in '0', '.8':
        r = json.loads(subprocess.run([PROGRAM, 'run', a, '--threads', '2', '--json', '--max-tokens', '80', '--context', '400', '--temperature', t, '--seed', str(i), q], capture_output=True).stdout)
        print(i, t, {k: r[k] for k in ('tokens', 'passes', 'guessed', 'right', 'drafted', 'drafted_right')})
with zd.Model(a) as big, big.scout(b) as sc, big.session(200) as x, sc.session(200) as y:
    ids = np.random.default_rng(0).integers(0, 1000, 60)
    (h, st), = zd.run([(x, ids)], True)
    (g, own), = zd.run([(y, ids[1:])], [st[:-1]])
    e = np.abs(g - h[1:]).max(1) / np.abs(h[1:]).max(1)
    print('error of the result', np.median(e), e.max())
    A, B = big.select(h[1:], 5)[0], sc.select(g, 5)[0]
    print((A[:, 0] == B[:, 0]).mean()); print(A[:4], B[:4])
import shutil; shutil.rmtree(d)
