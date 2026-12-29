"""gen.py BUILD MODEL OUT.jsonl LEARN|TEST [MAX]: the exact file answers the questions of asks.py in an open server, temperature .6. One line for every answer: kind, question, effort, thoughts, answer"""
import http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']; sys.path.insert(0, S + '/t/v2'); import asks
B, M, OUT, SET = sys.argv[1:5]; MAX = int(sys.argv[5]) if len(sys.argv) > 5 else 420; Q = getattr(asks, SET); done = set()
if os.path.exists(OUT): done = {json.loads(x)['question'] for x in open(OUT)}
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([B + '/zerodram', 'serve', M, '--port', str(port), '--power', os.environ.get('POWER', 'auto'), '--readings', '0', '--tied'], stdin=subprocess.PIPE, env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-draft', ZERODRAM_FOLDER=os.path.dirname(M)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(1200):
    try: socket.create_connection(('127.0.0.1', port), 1).close(); break
    except OSError: time.sleep(.05)
begin, words, n = time.time(), 0, 0
order = [(k, q) for i in range(max(map(len, Q.values()))) for k in Q for q in Q[k][i:i + 1]]  # all kinds in turn, so a part is balanced, too
try:
    for i, (kind, q) in enumerate(order):
        think = q[0] == '+'; q = q.lstrip('+')
        if q in done: continue
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=300); body = dict(messages=[dict(role='user', content=q)], max_tokens=MAX + 500 * think, temperature=.6, top_p=.95, top_k=40, seed=1000 + i, reasoning_effort='low' if think else 'none')
        c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); a = r['choices'][0]; u = r['usage']['completion_tokens']; words += u; n += 1
        with open(OUT, 'a') as f: f.write(json.dumps(dict(kind=kind, question=q, effort='low' if think else 'none', thoughts=a['message'].get('reasoning_content') or '', answer=a['message']['content'] or '', end=a['finish_reason'], tokens=u), ensure_ascii=False) + '\n')
        if n % 10 == 0: print(n, 'answers', words, 'words', f'{words / (time.time() - begin):.1f} per second', os.popen(S + '/temp').read().strip(), flush=True)
finally: p.stdin.close(); p.wait(30)
print(n, 'answers', words, 'words', f'{time.time() - begin:.0f} s')
