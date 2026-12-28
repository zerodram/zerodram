"""think.py BUILD FOLDER OUT MODEL...: questions with one right answer that need some thoughts, in the deep mode of the app, for every model: how long the thoughts are, is the answer right"""
import hashlib, http.client, json, os, re, socket, subprocess, sys, time
S = os.environ['S']; build, folder, out = sys.argv[1:4]; COOL = float(os.environ.get('COOL', 48)); END = '\n\nEnd with a line "Answer: X" (X: only the number).'; EFFORT = os.environ.get('EFFORT', 'high'); BUDGET = int(os.environ.get('BUDGET', 4000)); T = float(os.environ.get('T', .6))
Q = [('How many positive integers up to 1000 are divisible by 3 or by 5, but not by both?', '401'), ('How many ordered pairs (a, b) of positive integers with a + b = 100 have no common divisor except 1?', '40'),
     ('In how many ways can 8 people sit around a round table if two particular persons must not sit next to each other? Rotations count as the same.', '3600'), ('Quanti numeri di 4 cifre hanno le cifre in ordine strettamente crescente?', '126'),
     ('What does this Python program print?\n\ndef f(n):\n    return n if n < 2 else f(n - 1) + 2 * f(n - 2)\n\nprint(f(10))', '341'), ('Un cubo con lo spigolo di 10 cm viene dipinto fuori e poi tagliato in 1000 cubetti da 1 cm. Quanti cubetti hanno esattamente due facce dipinte?', '96'),
     ('How many trailing zeros does 250! (factorial) have?', '62'), ('Marco ha il doppio degli anni che aveva Luca quando Marco aveva gli anni che Luca ha adesso. La somma delle loro età è 49. Quanti anni ha Marco?', '28'),
     ('What is the expected number of rolls of a fair die until all six faces have appeared? Give one decimal.', '14[.,]7'), ('What does this Python program print?\n\na = [3, 1, 2]\nb = a[:]\nb.sort()\na.append(b.pop())\nprint(sum(x * i for i, x in enumerate(a)) + len(b))', '16'),
     ('Trova il resto della divisione di 7^222 per 100.', '49'), ('A bag has 5 red and 4 blue balls. Three are drawn without replacement. In how many of the 84 possible draws are at least two of them red?', '50')]
heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])
only = [int(x) for x in os.environ['ONLY'].split(',')] if 'ONLY' in os.environ else range(len(Q)); rows = json.load(open(out)) if os.path.exists(out) else []
if subprocess.run(['pgrep', '-f', '^/Applications/ZeroDRAM.app/Contents/MacOS'], capture_output=True).returncode == 0: sys.exit('the app of the user is open')
for name in sys.argv[4:]:
    with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
    p = subprocess.Popen([build + '/zerodram', 'serve', f'{folder}/{name}.zdram', '--port', str(port), '--power', 'auto', '--readings', '0'], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=folder), stderr=subprocess.DEVNULL)
    try:
        for _ in range(600):
            try: socket.create_connection(('127.0.0.1', port), 1).close(); break
            except OSError: time.sleep(.05)
        for i in only:
            for _ in range(120):
                if heat() < COOL: break
                time.sleep(1)
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=300); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=Q[i][0] + END)], temperature=T, top_p=.95, top_k=40, seed=7, max_tokens=BUDGET + 1500, reasoning_effort=EFFORT, thinking_budget=BUDGET, store=False)), {'Content-Type': 'application/json'})
            r = json.loads(c.getresponse().read()); m = r['choices'][0]['message']; z = r['zerodram']; n = r['usage']['completion_tokens']; said = m['content']; got = re.findall(r'[Aa]nswer\W+([\d.,]+)', said); ok = bool(got) and re.fullmatch(Q[i][1] + r'[.,]?0*[.,]?', got[-1]) is not None
            thoughts = m.get('reasoning_content') or ''; rows.append(dict(model=name, folder=folder, i=i, ok=ok, tokens=n, thoughts=thoughts, text=said, ms=z['total_ms'], first=z['first_ms'])); json.dump(rows, open(out, 'w'), ensure_ascii=False)
            print(f"{name:18s} {i:2d} {'right' if ok else 'WRONG'} {n:5d} words, thoughts {len(thoughts):6d} letters, answer {len(said):5d}, {(n - 1) / (z['total_ms'] - z['first_ms']) * 1e3:5.1f} words/s, {z['total_ms'] / 1e3:.0f} s", flush=True)
    finally: p.terminate(); p.wait()
for name in dict.fromkeys(r['model'] for r in rows): v = [r for r in rows if r['model'] == name]; print(f"{name}: {sum(r['ok'] for r in v)} of {len(v)} right, {sum(r['tokens'] for r in v)} words, thoughts {sum(len(r['thoughts']) for r in v)} letters, {sum(r['ms'] for r in v) / 1e3:.0f} s")
