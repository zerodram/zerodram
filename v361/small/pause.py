"""pause.py MODEL MEMORY N..: reading times when there is a pause before every text, as when somebody asks. The same texts for every build"""
import sys, time, os, subprocess, warnings, zerodram as zd
warnings.filterwarnings('ignore')
S = '/private/tmp/claude-501/s/054643510231/scratchpad'; zd.power(os.environ.get('P', 'full'))
with zd.Model(sys.argv[1], 8, 64, int(float(sys.argv[2]))) as m:
    ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist(); time.sleep(3); at = 0; out = {}
    for n in list(map(int, sys.argv[3:])) * int(os.environ.get('TIMES', 4)):
        s = m.session(9000); a = m.stats()['experts_read']; t = time.time(); s.append(ids[at:at + n]); t = time.time() - t; at = (at + n) % 14000
        out.setdefault(n, []).append((round(t, 2), m.stats()['experts_read'] - a)); s.close(); time.sleep(1.5)
    for n, v in out.items(): print(n, 'tokens:', ' '.join(f'{t:.2f} s ({e})' for t, e in v), ' best', min(t for t, _ in v))
