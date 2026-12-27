"""real.py MODEL N MODE GB: reads N tokens of public files, says which way they went."""
import os, sys, time, subprocess
import zerodram as zd
M, N, MODE, GB = sys.argv[1], int(sys.argv[2]), sys.argv[3], float(sys.argv[4]); S = '/private/tmp/claude-501/s/054643510231/scratchpad'
zd.power(MODE)
with zd.Model(M, None, 32 | 64, int(GB * 1e9)) as m:
    ids = m.encode(open(S + '/t/prof/public.txt', encoding='utf-8').read())[:N]
    with m.session(N + 400) as s:
        t = time.time(); s.append(ids); t = time.time() - t
        print(f'{N} tokens in {t:.1f} s, {N / t:.0f}/s, neural {m.stats()["neural"]}', subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.strip(), flush=True)
