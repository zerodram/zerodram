"""tail.py BUILD LETTERS...: the requests of the page again without the page: a long text from the disk, then so many letters more of another text (as passages), timed"""
import http.client, json, os, subprocess, sys, time, socket
S = os.environ['S']; build = sys.argv[1]; N = [int(x) for x in sys.argv[2:]]
bodies = [json.loads(x) for x in json.load(open(S + '/t/mega/page/private/bodies.json'))]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', os.environ.get('POWER', 'auto'), '--tied'] + os.environ.get('ARGS', '').split(), env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-whole', ZERODRAM_FOLDER=S + '/t/pair/models'), stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
def call(body):
    body = dict(body, stream=False, store=False); body.pop('stream_options', None)
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=300); c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
def show(name, t, r): u = r['usage']; z = r.get('zerodram', {}); print(f"{name:12} {time.time() - t:6.2f} s, prompt {u['prompt_tokens']}, new {u['prompt_tokens'] - u['prompt_tokens_details']['cached_tokens']}, first {z.get('first_ms', 0) / 1e3:.2f}, {heat()} C", flush=True)
try:
    for _ in range(400):
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.05)
    t = time.time(); r = call(bodies[0]); show('the text', t, r)
    text = open(S + '/t/mega/page/manual.txt').read(); base = bodies[0]['messages']; at = 200000
    for n in N:  # each time other passages
        m = json.loads(json.dumps(base)); m[-1]['content'] += '\n\n[…]\n' + text[at:at + n]; at += n
        t = time.time(); r = call(dict(bodies[0], messages=m)); show(f'{n} letters', t, r); time.sleep(float(os.environ.get('REST', '3')))
finally: p.terminate(); p.wait()
