"""lag.py PROGRAM_FOLDER OUT [serve options]: how much another program suffers while ZeroDRAM opens a model, writes and reads"""
import http.client, json, os, re, subprocess, sys, threading, time
S = os.environ['S']; build, out, more = sys.argv[1], sys.argv[2], sys.argv[3:]
if subprocess.run(['pgrep', '-f', '^/Applications/ZeroDRAM.app/Contents/MacOS'], capture_output=True).stdout: sys.exit('the app is open')
M = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram'); SECS = int(os.environ.get('SECS', 70))
probe = subprocess.Popen([S + '/t/lag/probe', str(SECS)], stdout=subprocess.PIPE, text=True); rows = []
def listen():
    for l in probe.stdout: rows.append([float(x) for x in l.split()])
threading.Thread(target=listen, daemon=True).start()
sys_rows = []; stop = False
def vm():
    s = subprocess.run(['vm_stat'], capture_output=True, text=True).stdout; g = lambda k: int(re.search(k + r':\s+(\d+)', s)[1])
    return [time.time(), g('Pages free'), g('File-backed pages'), g('Anonymous pages'), g('Pages wired down'), g('Pages occupied by compressor'), g('Compressions'), g('Decompressions'), g('Swapouts'), g('Swapins')]
def watch():
    while not stop: sys_rows.append(vm()); time.sleep(.5)
threading.Thread(target=watch, daemon=True).start()
marks = []; mark = lambda s: marks.append((time.time(), s)); mark('rest'); time.sleep(5)
import atexit; atexit.register(lambda: p.poll() is None and p.terminate())
env = dict(os.environ, ZERODRAM_CACHE=S + '/t/lag/cache')
mark('open'); p = subprocess.Popen([build + '/zerodram', 'serve', M, '--port', '8794', '--power', 'auto', *more], stdout=subprocess.DEVNULL, stderr=open(out + '.err', 'w'), env=env, cwd='/')
def call(path, body=None, wait=100):
    c = http.client.HTTPConnection('127.0.0.1', 8794, timeout=wait); c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'} if body else {}); r = c.getresponse(); return json.loads(r.read())
for i in range(200):
    try: call('/health'); break
    except Exception: time.sleep(.1)
mark('opened'); time.sleep(.3); H = lambda: (lambda m: f"held {m['weights_held'] / 1e9:.2f} GB, left to others {m['returned'] / 1e9:.2f}")(call('/health')['memory']); print('opened', H()); time.sleep(9.7); print('after 10 s', H())
def ask(text, n):
    t = time.time(); r = call('/v1/chat/completions', dict(messages=[dict(role='user', content=text)], max_tokens=n, temperature=0)); d = time.time() - t; u = r['usage']; return u['prompt_tokens'], u['completion_tokens'], round(d, 2), r.get('timings', {})
mark('write'); a = ask('Racconta in breve la storia della città di Bologna.', 180); print('write', *a[:3], round(a[1] / a[2], 1), 'per s')
mark('pause'); print('written', H()); time.sleep(3)
mark('read'); a = ask(open(S + '/t/lag/long.txt').read() + '\n\nDi che cosa parla?', 1); print('read', *a[:3], round(a[0] / a[2]), 'per s')
mark('after'); probe.wait(); stop = True; h = call('/health'); print({k: round(v / 1e9, 2) for k, v in h['memory'].items() if v > 1e7}); p.terminate(); p.wait()
json.dump(dict(rows=rows, vm=sys_rows, marks=marks), open(out, 'w')); marks.append((time.time(), 'end'))
for (a, name), (b, _) in zip(marks, marks[1:]):
    r = [x for x in rows if a < x[0] <= b + .5]; v = [x for x in sys_rows if a <= x[0] <= b]
    if r and len(v) > 1: print(f"{name:8} {b - a:5.1f} s | another program: median {sorted(x[1] for x in r)[len(r) // 2]:5.1f} ms, worst {max(x[2] for x in r):7.1f} ms | squeezed {(v[-1][6] - v[0][6]) * 16384 / 1e9:5.2f} GB, brought back {(v[-1][7] - v[0][7]) * 16384 / 1e9:5.2f}, to disk {(v[-1][8] - v[0][8]) * 16384 / 1e9:5.2f} | free {min(x[1] for x in v) * 16384 / 1e9:.2f}, files {v[-1][2] * 16384 / 1e9:.1f}, own {v[-1][3] * 16384 / 1e9:.1f}, fixed {v[-1][4] * 16384 / 1e9:.1f}, squeezed {v[-1][5] * 16384 / 1e9:.1f}")
