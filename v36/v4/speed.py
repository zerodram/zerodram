"""speed.py MODEL N neural|processor [MEMORY GB]: reads N random tokens once."""
import os, subprocess, sys, time, numpy as np, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
P, n, way = sys.argv[1], int(sys.argv[2]), sys.argv[3]; memory = float(sys.argv[4]) if len(sys.argv) > 4 else 8.59
zd.power(os.environ.get('MODE', 'full'))
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
ids = np.random.default_rng(3).integers(0, 1024, n).tolist()
with zd.Model(P, 0, 24 + (64 if way == 'neural' else 0), int(memory * 1e9)) as m, m.session(n + 40) as s:
    a = m.stats(); h0 = heat(); t = time.time(); c = time.process_time(); h = s.append(ids); t = time.time() - t; c = time.process_time() - c; b = m.stats()
    print(f'{way:9} {n} tokens in {t:.2f} s, processor {c:.1f} s, {h0} -> {heat()} C, helped {b["neural"]}, experts read {b.get("experts_read", 0) - a.get("experts_read", 0)}, {np.abs(h).sum():.3f}', {k: v for k, v in b.items() if 'peak' in k or 'bytes' in k and v}, flush=True)
