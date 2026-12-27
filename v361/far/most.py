"""most.py: the longest conversation with a small random model: neural engine and processor, then some single tokens."""
import sys, time
sys.path.insert(0, '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/tests')
import numpy as np, zerodram as zd
from test_engine import largest_error
N = 262144; ids = np.random.default_rng(3).integers(0, 1024, N); out = {}
for name, flags in ('neural', 64), ('processor', 0):
    with zd.Model('/private/tmp/claude-501/s/054643510231/scratchpad/t/far/small.zdram', None, flags) as m:
        assert m.positions == N, m.positions
        with m.session(N) as s:
            t = time.time(); h = [s.append(ids[:N - 40])]; t = time.time() - t
            h += [s.append([int(i)]) for i in ids[N - 40:]]; out[name] = np.array(h)
            print(name, 'helped', m.stats()['neural'], f'{t:.1f} s', flush=True)
            try: s.append([1])
            except zd.Error as e: print('one more:', e)
e = largest_error(out['neural'], out['processor']); print('median difference %.4f, largest %.4f' % (np.median(e), e.max()))
