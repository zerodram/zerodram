"""few.py BUILD MODEL ROUNDS NAME...: single tasks of the exam again and again, each round with another seed"""
import http.client, json, os, re, subprocess, sys, time
S = os.environ['S']; sys.path[:0] = [S + '/t/v2']; import tasks
build, model, rounds, names = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
old = eval(re.search(r'^T = (\[.*?^\])', open(S + '/t/rel381/code.py').read(), re.S | re.M)[1]); every = [('py', h, f'Write a Python function `{h}` that {w}. Only the code.', t) for h, w, t in old] + tasks.T
todo = [x for x in every if x[1].split('(')[0] in names or 'all' in names]
p = subprocess.Popen([build + '/zerodram', 'serve', model, '--port', '47631', '--power', 'auto', '--readings', '0'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache'))
for _ in range(600):
    try: c = http.client.HTTPConnection('127.0.0.1', 47631, timeout=5); c.request('GET', '/health'); c.getresponse().read(); break
    except OSError: time.sleep(.1)
good = {}; why = {}; t0 = time.time(); words = 0
try:
    for k in range(rounds):
        for i, (kind, name, text, test) in enumerate(todo):
            c = http.client.HTTPConnection('127.0.0.1', 47631, timeout=300); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text)], max_tokens=1500, temperature=float(os.environ.get('TEMP', .6)), top_p=float(os.environ.get('TOP', .95)), top_k=40, seed=1000 * k + i, reasoning_effort='none')), {'Content-Type': 'application/json'})
            r = json.loads(c.getresponse().read()); c.close(); a = r['choices'][0]['message']['content']; words += r['usage']['completion_tokens']; ok, w = tasks.check(kind, name, test, a); good.setdefault(name, []).append(ok)
            if not ok: why.setdefault(name, []).append(w[:60])
            if os.environ.get('SHOW'): print('---', name, k, ok); print(a)
finally: p.stdin.close(); p.terminate(); p.wait(30)
print({k: f'{sum(v)}/{len(v)}' for k, v in good.items()}, 'together', sum(map(sum, good.values())), 'of', sum(map(len, good.values())), f'{words} words, {time.time() - t0:.0f} s'); print(why)
