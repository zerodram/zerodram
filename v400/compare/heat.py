"""heat.py NAME WORDS QUESTION COMMAND...: one long answer of a server, and every second the speed and the hottest place of the chip"""
import json, os, subprocess, sys, threading, time, urllib.request
S = os.environ['S']; name, words, question, *cmd = sys.argv[1:]; port = 47700; cmd = [x.replace('{port}', str(port)) for x in cmd]
def temp(): return [float(x) for x in subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[:2]]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for i in range(600):
        try: urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2).read(); break
        except Exception: time.sleep(.1)
    def ask(q, n, on=None):
        body = dict(messages=[dict(role='user', content=q)], max_tokens=n, temperature=.6, stream=True, reasoning_effort='low')
        r = urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}); c = 0
        for line in urllib.request.urlopen(r, timeout=300):
            if line.startswith(b'data: {'):
                x = json.loads(line[6:]); d = (x.get('choices') or [{}])[0].get('delta', {})
                if d.get('content') or d.get('reasoning_content'):
                    c += 1
                    if on: on(c)
        return c
    ask('Say hello.', 8)
    for i in range(90):
        if temp()[0] <= 42: break
        time.sleep(1)
    state = dict(n=0); done = threading.Event(); rows = []
    def watch():
        t0, last = time.time(), 0
        while not done.is_set():
            time.sleep(2); n = state['n']; rows.append((round(time.time() - t0), n, round((n - last) / 2, 1), *temp())); last = n
    w = threading.Thread(target=watch); t = time.time(); w.start(); n = ask(question, int(words), lambda c: state.update(n=c)); t = time.time() - t; done.set(); w.join()
    print(name, n, 'pieces', round(n / t, 1), 'per second'); print(' '.join(f'{a}s:{r:g}/s@{h:.0f}/{m:.0f}' for a, _, r, h, m in rows))
finally:
    p.stdin.close(); p.terminate(); p.wait()
