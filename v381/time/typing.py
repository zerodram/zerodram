"""typing.py BUILD MODEL ARGS...: questions that arrive word by word as the page sends them, then the whole request: where the time to the first word goes. env STEP (words per request), PAUSE (s between), LAST (s before the end)"""
import json, os, subprocess, sys, time, urllib.request
S = os.environ['S']; build, model, *args = sys.argv[1:]; P = 8797; U = f'http://127.0.0.1:{P}'
Q = ["Perché il cielo di notte è buio se ci sono infinite stelle?", "How do I make a good pizza dough at home?", "Qual è la differenza tra un virus e un batterio?", "What were the main causes of the French Revolution?", "Come funziona il motore di una automobile elettrica?", "Explain how a transistor works in simple words", "Quali sono le regioni italiane con più abitanti?", "Give me three tips to learn chess openings quickly"]
p = subprocess.Popen([build + '/zerodram', 'serve', model, '--port', str(P), *args], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=open(S + '/t/gap/typing.log', 'w'), env={**os.environ, 'ZERODRAM_CACHE': S + '/t/small/cache-speed'})
def ask(body):
    r = urllib.request.Request(U + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}); t = time.time(); j = json.load(urllib.request.urlopen(r, timeout=100)); return j, 1000 * (time.time() - t)
def body(text, n, **more): return dict(messages=[dict(role='user', content=text)], max_tokens=n, temperature=0, reasoning_effort='none', user='x' + str(i), **more)
try:
    for _ in range(100):
        try: urllib.request.urlopen(U + '/health', timeout=2); break
        except Exception: time.sleep(.2)
    i = -1; ask(body('Hello', 20)); step, pause, last = int(os.environ.get('STEP', 2)), float(os.environ.get('PAUSE', .5)), float(os.environ.get('LAST', .3))
    for i, q in enumerate(Q[:int(os.environ.get('MANY', 8))]):
        w = q.split(' '); times = []; time.sleep(float(os.environ.get('REST', 2)))
        for k in range(step, len(w), step) if step else []:
            j, ms = ask(body(' '.join(w[:k]), 0, continue_final_message=not (k == step and os.environ.get('FIRST')))); times.append(round(ms)); time.sleep(pause)
        if os.environ.get('ALL'): j, ms = ask(body(q, 0, continue_final_message=os.environ['ALL'] != 'ends')); times.append(round(ms))
        time.sleep(last); j, ms = ask(body(q, int(os.environ.get('N', 1)))); z = j['zerodram']
        print(i, 'read', times, 'first', round(z['first_ms']), 'cached', j['usage'].get('prompt_tokens_details', {}).get('cached_tokens'), 'of', j['usage']['prompt_tokens'], {k: (round(v, 1) if isinstance(v, float) else v) for k, v in z.items() if k not in ('first_ms',)}, flush=True)
finally: p.stdin.close(); p.terminate(); p.wait()
