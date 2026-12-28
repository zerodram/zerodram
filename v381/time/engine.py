"""engine.py BUILD MODEL ARGS...: one short answer, then what the server says about its memory"""
import http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']; build, model, *args = sys.argv[1:]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/sieve/models/' + model + '.zdram', '--port', str(port), '--power', 'auto', '--readings', '0', *args], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=S + '/t/sieve/models'))
def call(path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'}); return json.loads(c.getresponse().read())
try:
    for _ in range(400):
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.05)
    call('/v1/chat/completions', dict(messages=[dict(role='user', content='Explain how a refrigerator works.')], max_tokens=60, reasoning_effort='none')); print(json.dumps(call('/engine')['memory'], indent=1))
finally: p.terminate(); p.wait()
