"""eight.py BUILD MODEL ARGS...: a server that stays open answers eight questions with 8 seconds between them, as in the app (--power auto)"""
import http.client, json, os, socket, subprocess, sys, time, statistics as st
S = os.environ['S']; build, model, *args = sys.argv[1:]; PAUSE = float(os.environ.get('PAUSE', 8)); MAX = int(os.environ.get('MAX', 300))
Q = ['Explain in about 200 words how a refrigerator works.', 'Spiega in circa 200 parole che cosa fa il fegato.', 'Write a Python function that checks whether a string is a palindrome, and explain it.', 'What are the main causes of the French Revolution?', 'Quali sono le differenze tra mitosi e meiosi?',
     'Write a short story about a lighthouse keeper who finds a letter.', 'Give me a plan for learning to run 5 km in eight weeks.', 'Solve step by step: a train travels 180 km in 2 hours and then 90 km in 1.5 hours. What is its average speed?']
heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])
if subprocess.run(['pgrep', '-f', '^/Applications/ZeroDRAM.app/Contents/MacOS'], capture_output=True).returncode == 0: sys.exit('the app of the user is open')
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([build + '/zerodram', 'serve', model, '--port', str(port), '--power', 'auto', '--readings', '0', *args], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=os.path.dirname(model)), stderr=subprocess.PIPE if os.environ.get('SHOW') else subprocess.DEVNULL)
def ask(text, n):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text)], temperature=.6, seed=7, max_tokens=n, reasoning_effort='none', store=False)), {'Content-Type': 'application/json'}); return json.loads(c.getresponse().read())
try:
    for _ in range(600):
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.05)
    V = []
    for i, q in enumerate(Q):
        h = heat(); r = ask(q, MAX); z = r['zerodram']; n = r['usage']['completion_tokens']; v = (n - 1) / (z['total_ms'] - z['first_ms']) * 1e3; V.append((v, z['first_ms'] / 1e3)); mem = subprocess.run(['footprint', str(p.pid)], capture_output=True, text=True).stdout.split('Footprint:')[1].split('(')[0].strip() if i in (1, 7) else ''
        print(f"{i} {h:.0f} -> {heat():.0f} °C, {n} words, {v:.1f} words/s, first {z['first_ms'] / 1e3:.2f} s, passes {z.get('passes', '?')}, drafted {z.get('drafted', '?')} right {z.get('accepted', '?')} {mem}", flush=True)
        if i < 7: time.sleep(PAUSE)
    a, b = zip(*V); print(f'speed {min(a):.0f} to {max(a):.0f}, median {st.median(a):.1f}; first word median {st.median(b):.2f} s, largest {max(b):.2f}')
finally:
    p.terminate(); p.wait()
