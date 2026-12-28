"""abb.py MODEL QUESTIONS ORDER BUILD...: the same answers (same seed, as in the app) with different builds, each from a cool chip.
ORDER: letters, one for every run: a is the first of the variants. Prints words per second, the time of the first word, and a digest of the text"""
import hashlib, http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']; Q = ['Explain in about 200 words how a refrigerator works.', 'Spiega in circa 200 parole che cosa fa il fegato.', 'Write a Python function that checks whether a string is a palindrome, and explain it.', 'Quali sono le differenze tra mitosi e meiosi? Fai una tabella.']
heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]); COOL = float(os.environ.get('COOL', 45)); MAX = int(os.environ.get('MAX', 300)); EFFORT = os.environ.get('EFFORT', 'none')
def run(model, build, q, args):
    for _ in range(100):
        if heat() < COOL: break
        time.sleep(1)
    with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
    p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/sieve/models/' + model + '.zdram', '--port', str(port), '--power', 'auto', '--readings', '0', *args], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=S + '/t/sieve/models'), stderr=subprocess.DEVNULL)
    def ask(text, n, seed):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text)], temperature=.6, top_p=.95, top_k=40, seed=seed, max_tokens=n, reasoning_effort=EFFORT)), {'Content-Type': 'application/json'}); return json.loads(c.getresponse().read())
    try:
        for _ in range(400):
            try: socket.create_connection(('127.0.0.1', port), 1).close(); break
            except OSError: time.sleep(.05)
        ask('Hello', 20, 1); time.sleep(5)
        r = ask(q, MAX, 7); z = r['zerodram']; n = r['usage']['completion_tokens']; m = r['choices'][0]['message']; c = http.client.HTTPConnection('127.0.0.1', port); c.request('GET', '/engine'); e = json.loads(c.getresponse().read()); w = e['work']; (print(json.dumps(e)) if os.environ.get('SHOW') else 0)
        return f"{(n - 1) / (z['total_ms'] - z['first_ms']) * 1e3:5.1f} words/s, first {z['first_ms'] / 1e3:.2f} s, {n} words, {w['passes']} passes, drafted {w['drafted']} right {w['drafted_right']}, text {hashlib.md5((str(m.get('reasoning_content')) + str(m['content'])).encode()).hexdigest()[:6]}, {heat():.0f} °C"
    finally: p.terminate(); p.wait()
model, qs, order = sys.argv[1:4]; builds = sys.argv[4:]
for q in qs.split(','):
    for c in order: b = builds[ord(c) - 97]; print(f'{model} question {q} {os.path.basename(b):8}', run(model, b, Q[int(q)], os.environ.get('ARGS', '').split()), flush=True)
