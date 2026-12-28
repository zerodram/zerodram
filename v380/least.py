"""least.py BUILD: the longest conversation with a memory limit"""
import http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']; build = sys.argv[1]
for mb in (2000, 2500, 3000, 4000, 6000, 8000, 0):
    with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
    p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port)] + (['--memory', str(mb)] if mb else []), env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-least', ZERODRAM_FOLDER=S + '/t/pair/models'), stderr=subprocess.PIPE, text=True)
    r = None
    for _ in range(300):
        try:
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=20); c.request('GET', '/engine'); r = json.loads(c.getresponse().read()); break
        except OSError: time.sleep(.05)
    s = (r or {}).get('settings', {}); print(mb or 'automatic', {k: s.get(k) for k in ('longest', 'context', 'memory')}, flush=True)
    p.terminate(); p.wait()
