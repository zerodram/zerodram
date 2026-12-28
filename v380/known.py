import http.client, json, os, subprocess, sys, time, socket
S = os.environ['S']; build, N = sys.argv[1], sys.argv[2]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
text = open(S + f'/t/mega/perl{N}.txt').read()
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--readings', '20000'], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-mega', ZERODRAM_FOLDER=S + '/t/pair/models'), stderr=open(S + '/t/mega/ask.err', 'w'))
def call(path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=50)
    c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
try:
    for _ in range(400):
        try: call('/health'); break
        except OSError: time.sleep(.05)
    for e in ('none', 'low', 'high', None):
        t = time.time(); r = call('/engine/tokens', dict(messages=[dict(role='user', content='Here is a text.\n\n' + text + '\n\n' + 'Which number opens the blue cabinet?')], known=True, **({'reasoning_effort': e} if e else {})))
        print(e, {k: v for k, v in r.items() if not isinstance(v, list)}, '%.2f s' % (time.time() - t), flush=True)
finally: p.terminate(); p.wait()
