"""laps.py MODEL MEMORY N...: reads texts of these lengths one after the other, each in a session of its own after PRE tokens"""
import sys, time, os, subprocess, zerodram as zd
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
zd.power(os.environ.get('P', 'full'))
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
with zd.Model(sys.argv[1], 8, int(os.environ.get('F', 64)), int(float(sys.argv[2]))) as m:
    ids = m.encode(open(S + '/t/read/pdf.txt').read()).tolist()
    print(len(ids), 'tokens in the text', flush=True)
    time.sleep(float(os.environ.get('W', 8)))
    s = m.session(200000)
    at = 0
    for n in map(int, sys.argv[3:]):
        text = [ids[(at + i) % len(ids)] for i in range(n)]
        a = m.stats()
        t = time.time()
        s.append(text)
        u = time.time() - t
        b = m.stats()
        r = (b.experts_read - a.experts_read) if hasattr(b, 'experts_read') else b['experts_read'] - a['experts_read']
        at += n
        print(f'{n:6d} {u:6.2f} s  {u / n * 1e3:6.2f} ms/token  experts read {r}  {heat()} C', flush=True)
        time.sleep(float(os.environ.get('GAP', 1)))
