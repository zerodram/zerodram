# later.py MODEL GB FIRST,SECOND,...: how fast new text is read in a conversation that has already some
import sys, time, zerodram as zd
model, gb, parts = sys.argv[1], float(sys.argv[2]), [int(x) for x in sys.argv[3].split(',')]
zd.power(sys.argv[4] if len(sys.argv) > 4 else 'auto')
S = '/private/tmp/claude-501/s/054643510231/scratchpad/t/'
from subprocess import run
hot = lambda: float(run([S[:-2] + 'temp'], capture_output=True, text=True).stdout.split()[0])
with zd.Model(model, None, 8 | 64, int(gb * 1e9)) as m:
    ids = [int(i) for i in m.encode(open(S + 'read/pdf.txt').read(), False)]
    s = m.session(sum(parts) + 600); at = 0
    for n in parts:
        a, h0, b, e = time.time(), hot(), m.stats()['neural'], m.stats()['experts_read'] if 'experts_read' in m.stats() else 0
        t = time.time(); s.append(ids[at:at + n]); t = time.time() - t
        g = time.time(); [s.append([ids[at + n + i]]) for i in range(20)]; g = time.time() - g
        print(f'{at:6d} + {n:5d}: {t:6.2f} s {n / t:5.0f}/s, neural {m.stats()["neural"] - b}, {h0:.0f} -> {hot():.0f} C, then {20 / g:.1f}/s', flush=True)
        at += n + 20
