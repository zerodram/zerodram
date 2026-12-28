import os, sys, json, subprocess, http.client, socket, time
S = os.environ['S']; build = sys.argv[1]; model = sys.argv[2]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/sieve/models/' + model + '.zdram', '--port', str(port), '--power', 'auto', '--readings', '0'], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=S + '/t/sieve/models'), stderr=subprocess.DEVNULL)
try:
    for _ in range(400):
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.05)
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content='Hello')], max_tokens=20, seed=1)), {'Content-Type': 'application/json'}); c.getresponse().read()
    c = http.client.HTTPConnection('127.0.0.1', port); c.request('GET', '/engine'); e = json.loads(c.getresponse().read()); print(json.dumps({k: v for k, v in e.items() if k in ('memory', 'work')}, indent=0)[:1800])
finally: p.terminate(); p.wait()
