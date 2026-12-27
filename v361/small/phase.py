"""phase.py MODEL MEMORY READ WRITE ROUNDS: reads READ tokens of a text, then writes WRITE tokens, and again"""
import sys, time, os, subprocess, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
zd.power(os.environ.get('P', 'full'))
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
read, write, rounds = map(int, sys.argv[3:6])
with zd.Model(sys.argv[1], 8, int(os.environ.get('F', 64)), int(float(sys.argv[2]))) as m:
    ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
    time.sleep(float(os.environ.get('W', 8)))
    s = m.session(200000)
    at = 0
    count = lambda: m.stats()['experts_read'] if isinstance(m.stats(), dict) else m.stats().experts_read
    for k in range(rounds):
        a, t = count(), time.time()
        h = s.append([ids[(at + i) % len(ids)] for i in range(read)])
        u, b = time.time() - t, count()
        at += read
        t = time.time(); laps = []
        for i in range(write):
            n = int(m.select(h, 1)[0][0]) if not isinstance(m.select(h, 1), int) else m.select(h, 1)
            h = s.append([n]); laps.append(time.time() - t)
        w, c = time.time() - t, count()
        first = laps[min(9, write - 1)] if write else 0
        print(f'read {read}: {u:5.2f} s, {b - a} experts; write {write}: {write / w if write else 0:5.1f}/s ({10 / first if write else 0:.1f}/s the first ten), {c - b} experts  {heat()} C', flush=True)
