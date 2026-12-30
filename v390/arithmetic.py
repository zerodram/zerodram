"""arithmetic.py MODEL.zdram OUT.jsonl [SECONDS]: the 40 sums of v400/exam/sums.py without thoughts, one after the other, until the time is over; and how often the guesses of its next words were right in these answers"""
import http.client, json, os, re, socket, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../v400/exam'); import sums
MODEL, OUT, LIMIT = sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 1e9
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([os.environ['ZERODRAM_PROGRAM'], 'serve', MODEL, '--port', str(port), '--readings', '0'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def call(way, path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=900); c.request(way, path, body and json.dumps(body), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
for _ in range(600):
    try: call('GET', '/health'); break
    except (OSError, ValueError): time.sleep(.5)
good = words = 0; begin = time.time(); wrong = []; done = 0
try:
    for i, (q, a) in enumerate(sums.M):
        if time.time() - begin > LIMIT: break
        q += ' Scrivi il risultato nell\'ultima riga così: Risposta: numero' if re.match(r'(Un |Quanti|In quanti)', q) else ' Give the result on the last line as: Answer: number'
        r = call('POST', '/v1/chat/completions', dict(messages=[dict(role='user', content=q)], max_tokens=1500, temperature=.6, top_p=.95, seed=200 + i, reasoning_effort='none', chat_template_kwargs=dict(enable_thinking=False)))
        t = r['choices'][0]['message'].get('content') or ''; n = r['usage']['completion_tokens']; words += n; ok = sums.right(t, a); good += ok; done += 1
        open(OUT, 'a').write(json.dumps(dict(sum=i, ok=ok, got=sums.number(t), want=float(a), tokens=n, answer=t), ensure_ascii=False) + '\n')
        if not ok: print('WRONG', i, sums.number(t), 'for', float(a), flush=True)
    s = time.time() - begin; e = json.dumps(call('GET', '/engine')); print(f'{good} of {done} sums, {words} words, {words / s:.2f} per second;', dict(re.findall(r'"(passes|written|guessed|right|drafted|drafted_right)": (\d+)', e)), flush=True)
finally: p.terminate(); p.wait(60)
