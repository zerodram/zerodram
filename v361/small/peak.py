"""peak.py BUILD LETTERS...: memory of the server while it reads texts one after the other (a chat that grows)"""
import http.client, json, os, subprocess, sys, threading, time
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
M = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')
p = subprocess.Popen([sys.argv[1] + '/zerodram', 'serve', M, '--port', '8794', '--power', 'full'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache'), cwd='/')
def call(path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', 8794, timeout=100); c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'} if body else {}); return json.loads(c.getresponse().read())
try:
    for i in range(200):
        try: call('/health'); break
        except Exception: time.sleep(.1)
    time.sleep(3); text = open(S + '/t/read/pdf.txt').read(); at = 0; chat = []
    m = call('/health')['memory']; print('open: own %.2f, peak %.2f' % (m['process'] / 1e9, m['process_peak'] / 1e9))
    for n in map(int, sys.argv[2:]):
        seen = []; stop = threading.Event()
        def watch():
            while not stop.is_set():
                m = call('/health')['memory']; seen.append((time.time(), m['process'] / 1e9, m['weights_held'] / 1e9)); time.sleep(.01)
        t = threading.Thread(target=watch); t.start(); t0 = time.time(); chat.append({'role': 'user', 'content': text[at:at + n]}); at += n
        r = call('/v1/chat/completions', {'messages': chat, 'max_tokens': int(os.environ.get('N', 1)), 'temperature': 0}); dt = time.time() - t0; stop.set(); t.join(); chat.append({'role': 'assistant', 'content': r['choices'][0]['message']['content']})
        top = max(seen, key=lambda x: x[1]); m = call('/health')['memory']; over = [x for x in seen if x[1] > 8.6]
        print(f"{r['usage']['prompt_tokens']} tokens, {dt:.2f} s: peak {m['process_peak'] / 1e9:.2f}, seen {top[1]:.2f} at {top[0] - t0:.2f} s, {len(over)} of {len(seen)} looks over 8.60" + (f", from {over[0][0] - t0:.2f} to {over[-1][0] - t0:.2f} s" if over else '') + f"; now {m['process'] / 1e9:.2f}", flush=True)
        if os.environ.get('SHOW'): print('   ', ' '.join(f'{a - t0:.2f}:{b:.2f}' for a, b, c in seen[::max(1, len(seen) // 24)]))
        if over: print('    around it (time:own/held):', ' '.join(f'{a - t0:.2f}:{b:.2f}/{c:.2f}' for a, b, c in seen if over[0][0] - .25 < a < over[-1][0] + .15))
        time.sleep(1)
finally: p.terminate(); p.wait()
