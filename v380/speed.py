"""speed.py ROUNDS NAME=BUILD...: normal answers, one build after the other, each from a cool chip"""
import http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']; Q = ['Explain in about 200 words how a refrigerator works.', 'Spiega in circa 200 parole che cosa fa il fegato.', 'Write a Python function that checks whether a string is a palindrome, and explain it.']
heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])
def run(build, q):
    for _ in range(90):
        if heat() < 44: break
        time.sleep(1)
    with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
    p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', 'auto', '--readings', '0'], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=S + '/t/pair/models'), stderr=subprocess.DEVNULL)
    def ask(text, n):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text)], temperature=0, max_tokens=n, reasoning_effort='none')), {'Content-Type': 'application/json'}); return json.loads(c.getresponse().read())
    try:
        for _ in range(400):
            try: socket.create_connection(('127.0.0.1', port), 1).close(); break
            except OSError: time.sleep(.05)
        ask('Hello', 20); time.sleep(6)
        r = ask(q, 300); z = r['zerodram']; n = r['usage']['completion_tokens']; return round((n - 1) / (z['total_ms'] - z['first_ms']) * 1e3, 1), round(z['first_ms'] / 1e3, 2), n
    finally: p.terminate(); p.wait()
builds = [x.split('=') for x in sys.argv[2:]]
for i in range(int(sys.argv[1])):
    q = Q[i % len(Q)]
    for name, b in (builds if i % 2 == 0 else builds[::-1]): print(i, name, *run(b, q), flush=True)
