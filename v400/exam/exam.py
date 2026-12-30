"""exam.py BUILD MODEL OUT [none|low] [ROUNDS] [KINDS]: 40 small programs (16 of code.py, 24 of tasks.py) that are run, and 40 sums, in an open server. OUT.jsonl gets every answer"""
import http.client, json, os, re, socket, subprocess, sys, time
S = os.environ['S']; sys.path[:0] = [S + '/t/v2']; import sums, tasks
B, M, OUT = sys.argv[1:4]; EFFORT = sys.argv[4] if len(sys.argv) > 4 else 'none'; ROUNDS = int(sys.argv[5]) if len(sys.argv) > 5 else 1; KINDS = (sys.argv[6] if len(sys.argv) > 6 else 'py,js,sql,sum').split(',')
old = eval(re.search(r'^T = (\[.*?^\])', open(S + '/t/rel381/code.py').read(), re.S | re.M)[1])
jobs = [('py', h, f'Write a Python function `{h}` that {w}. Only the code.', t, i) for i, (h, w, t) in enumerate(old)] + [(*x, 50 + i) for i, x in enumerate(tasks.T)] + [('sum', f'sum{i}', q + (' Scrivi il risultato nell\'ultima riga così: Risposta: numero' if re.match(r'(Un |Quanti|In quanti)', q) else ' Give the result on the last line as: Answer: number'), a, 200 + i) for i, (q, a) in enumerate(sums.M)]
jobs = [j for j in jobs if j[0] in KINDS]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([B + '/zerodram', 'serve', M, '--port', str(port), '--power', 'auto', '--readings', '0', '--tied', *os.environ.get('ARGS', '').split()], stdin=subprocess.PIPE, env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=os.path.dirname(M)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(1200):
    try: socket.create_connection(('127.0.0.1', port), 1).close(); break
    except OSError: time.sleep(.05)
score, words, begin = {}, 0, time.time()
try:
    for k in range(int(os.environ.get('FIRST', 0)), ROUNDS):
        for kind, name, text, test, i in jobs:
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=300); body = dict(messages=[dict(role='user', content=text)], max_tokens=1500, temperature=float(os.environ.get('TEMP', .6)), top_p=float(os.environ.get('TOP', .95)), top_k=40, seed=1000 * k + i, reasoning_effort=EFFORT)
            c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); a = r['choices'][0]['message']['content'] or ''; words += r['usage']['completion_tokens']
            ok, why = (sums.right(a, test), f'{sums.number(a)} for {float(test):.4f}') if kind == 'sum' else tasks.check(kind, name, test, a); score.setdefault(kind, []).append(ok)
            with open(OUT + '.jsonl', 'a') as f: f.write(json.dumps(dict(round=k, kind=kind, name=name, ok=ok, why='' if ok else why, tokens=r['usage']['completion_tokens'], answer=a), ensure_ascii=False) + '\n')
            if not ok: print('WRONG', k, name, why, flush=True)
finally: p.stdin.close(); p.wait(30)
print(os.path.basename(M), EFFORT, ', '.join(f'{k} {sum(v)} of {len(v)}' for k, v in score.items()), f'all {sum(map(sum, score.values()))} of {sum(map(len, score.values()))}, {words} words, {time.time() - begin:.0f} s,', os.popen(S + '/temp').read().strip())
