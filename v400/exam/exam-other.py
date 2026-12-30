"""exam-other.py LLAMA-SERVER MODEL.gguf OUT [none|low] [ROUNDS] [KINDS]: 40 small programs (16 of code.py, 24 of tasks.py) that are run, and 40 sums, in an open server. OUT.jsonl gets every answer"""
import http.client, json, os, re, socket, subprocess, sys, time
S = os.environ['S']; sys.path[:0] = [S + '/t/v2']; import sums, tasks
B, M, OUT = sys.argv[1:4]; EFFORT = sys.argv[4] if len(sys.argv) > 4 else 'none'; MORE = {'chat_template_kwargs': {'enable_thinking': False}} if EFFORT == 'none' else {'reasoning_effort': EFFORT}; ROUNDS = int(sys.argv[5]) if len(sys.argv) > 5 else 1; KINDS = (sys.argv[6] if len(sys.argv) > 6 else 'py,js,sql,sum').split(',')
old = eval(re.search(r'^T = (\[.*?^\])', open(S + '/t/rel381/code.py').read(), re.S | re.M)[1])
jobs = [('py', h, f'Write a Python function `{h}` that {w}. Only the code.', t, i) for i, (h, w, t) in enumerate(old)] + [(*x, 50 + i) for i, x in enumerate(tasks.T)] + [('sum', f'sum{i}', q + (' Scrivi il risultato nell\'ultima riga così: Risposta: numero' if re.match(r'(Un |Quanti|In quanti)', q) else ' Give the result on the last line as: Answer: number'), a, 200 + i) for i, (q, a) in enumerate(sums.M)]
jobs = [j for j in jobs if j[0] in KINDS]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([B, '-m', M, '--host', '127.0.0.1', '--port', str(port), '-c', '8192', '--jinja', *os.environ.get('ARGS', '').split()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
HOT = float(os.environ.get('HOT', 56))
def cool():
    while float(os.popen(S + '/temp').read().split()[0]) > HOT: time.sleep(2)
for _ in range(1200):
    try:
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=5); c.request('GET', '/health'); ok = c.getresponse().status == 200; c.close()
        if ok: break
    except OSError: pass
    time.sleep(.25)
score, words, begin = {}, 0, time.time()
try:
    for k in range(int(os.environ.get('FIRST', 0)), ROUNDS):
        for kind, name, text, test, i in jobs:
            cool(); c = http.client.HTTPConnection('127.0.0.1', port, timeout=300); body = dict(messages=[dict(role='user', content=text)], max_tokens=1500, temperature=float(os.environ.get('TEMP', .6)), top_p=float(os.environ.get('TOP', .95)), top_k=40, seed=1000 * k + i, **MORE)
            c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); a = r['choices'][0]['message']['content'] or ''; words += r['usage']['completion_tokens']
            ok, why = (sums.right(a, test), f'{sums.number(a)} for {float(test):.4f}') if kind == 'sum' else tasks.check(kind, name, test, a); score.setdefault(kind, []).append(ok)
            with open(OUT + '.jsonl', 'a') as f: f.write(json.dumps(dict(round=k, kind=kind, name=name, ok=ok, why='' if ok else why, tokens=r['usage']['completion_tokens'], answer=a), ensure_ascii=False) + '\n')
            if not ok: print('WRONG', k, name, why, flush=True)
finally: p.terminate(); p.wait(30)
print(os.path.basename(M), EFFORT, ', '.join(f'{k} {sum(v)} of {len(v)}' for k, v in score.items()), f'all {sum(map(sum, score.values()))} of {sum(map(len, score.values()))}, {words} words, {time.time() - begin:.0f} s,', os.popen(S + '/temp').read().strip())
