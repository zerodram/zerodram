"""speeds.py MODEL OUT GB "WAY MODE N;WAY MODE N;…": seconds for reading N tokens of public.txt from a cool chip. WAY neural or processor."""
import json, os, re, subprocess, sys, threading, time
import numpy as np, zerodram as zd
M, OUT, GB, PLAN = sys.argv[1:5]; S = '/private/tmp/claude-501/s/054643510231/scratchpad'
heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])
plan = [(w, p, int(n), bool(e)) for w, p, n, *e in (x.split() for x in PLAN.split(';'))]
def look():
    s = subprocess.run(['ioreg', '-rn', 'AppleSmartBattery'], capture_output=True, text=True).stdout
    return tuple(int(re.search('"%s"=(\\d+)' % k, s).group(1)) for k in ('AccumulatedSystemLoad', 'SystemLoadAccumulatorCount'))
def change():
    old = look()
    while look() == old: time.sleep(.5)
    return look()
text = open(S + '/t/prof/public.txt', encoding='utf-8').read()
for way in dict.fromkeys(w for w, *_ in plan):
    with zd.Model(M, None, 32 | (64 if way == 'neural' else 0), int(float(GB) * 1e9)) as m:
        most = max(x[2] for x in plan) + 8; ids = m.encode(text[:most * 6])[:most]; assert len(ids) == most, len(ids)
        with m.session(700) as s: s.append(ids[:600])  # everything is open
        for w, mode, n, energy in plan:
            if w != way: continue
            t = time.time()
            while heat() > 46 and time.time() - t < 240: time.sleep(5)
            if energy: a = change(); b = change(); idle = (b[0] - a[0]) / (b[1] - a[1]); a = b
            begin = heat(); zd.power(mode); seen, stop = [begin], threading.Event()
            def watch():
                while not stop.wait(1.5):
                    seen.append(heat())
                    if seen[-1] > 82: os._exit(3)
            w0 = threading.Thread(target=watch); w0.start()
            with m.session(n + 8) as s:
                before = m.stats()['neural']; t = time.time(); s.append(ids[:n]); t = time.time() - t; helped = m.stats()['neural'] - before
            stop.set(); w0.join(); zd.power('auto')
            more = {}
            if energy: b = change(); more = dict(joule=round((b[0] - a[0] - idle * (b[1] - a[1])) / 1e3), idle=round(idle / 1e3, 2))
            r = dict(model=os.path.basename(M), way=way, mode=mode, n=n, seconds=round(t, 2), helped=helped, begin=begin, hottest=max(seen), last=seen[-1], **more)
            open(OUT, 'a').write(json.dumps(r) + '\n'); print(r, flush=True)
