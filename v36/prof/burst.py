"""burst.py read N | write SECONDS [NAME=VALUE …]: from a cool chip, automatic; the time and the temperatures."""
import os, subprocess, sys, threading, time
for x in sys.argv[3:]: k, v = x.split('='); os.environ[k] = v
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
os.environ.setdefault('ZERODRAM_LIBRARY', S + '/t/v4/build/libzerodram.dylib')
import zerodram as zd
heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])
M = os.environ.get('MODEL') or os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
zd.power('auto'); what, n = sys.argv[1], int(sys.argv[2])
with zd.Model(M, None, 8 | 64, int(8.59e9)) as m:
    ids = m.encode(open(S + '/t/prof/public.txt').read()[:400000])
    with m.session(600) as s: s.append(ids[:512])
    t = time.time()
    while heat() > float(os.environ.get('BEGIN', 47)) and time.time() - t < 150: time.sleep(4)
    seen, over = [heat()], threading.Event()
    def watch():
        while not over.wait(.6): seen.append(heat())
    w = threading.Thread(target=watch); w.start(); t = time.time()
    if what == 'read':
        with m.session(n + 8) as s: s.append(ids[:n])
        print('%-28s read %d in %.2f s' % (' '.join(sys.argv[3:]), n, time.time() - t), end=' ')
    else:
        k = 0
        with m.session(4096) as s:
            s.append(ids[:300]); t = time.time()
            while time.time() - t < n: m.select(s.append([ids[300 + k]])); k += 1
        print('%-28s wrote %.1f/s for %d s' % (' '.join(sys.argv[3:]), k / (time.time() - t), n), end=' ')
    over.set(); w.join(); print('begin %.0f hottest %.1f |' % (seen[0], max(seen)), ' '.join('%.0f' % x for x in seen[:40]), flush=True)
