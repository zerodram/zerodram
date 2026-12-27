"""joule.py TOKENS neural|processor full|auto|cool: reads the document and prints the time and the energy of the processor cores."""
import os, sys, time, zerodram as zd
sys.path.insert(0, '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/bench')
from common import usage
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
F = 16 + (64 if sys.argv[2] == 'neural' else 0)
P = os.environ.get('MODEL') or os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
n = int(sys.argv[1]); zd.power(sys.argv[3])
m = zd.Model(P, 0, F, int(os.environ.get('MEMORY', '8590')) * 10**6)
ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
m.session(64).append(ids[:8])
with m.session(n + 8) as s:
    e = usage(os.getpid()); t = time.time(); s.append(ids[:n]); t = time.time() - t; f = usage(os.getpid())
print(*sys.argv[1:], '%.2f s, %.0f per second, cores %.0f J' % (t, n / t, (f['energy_mj'] - e['energy_mj']) / 1e3), {k: f[k] - e[k] for k in f if k in ('cpu_s', 'user_s', 'p_cycles', 'instructions', 'cycles')})
