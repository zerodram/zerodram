"""seeds.py BUILD OUT BUDGET SEEDS QUESTION RIGHT [server options]: how often is the answer right after thoughts that were cut?"""
import json, os, re, subprocess, sys, time, urllib.request
S = os.environ['S']; B, OUT, BUD, N, Q, RIGHT = sys.argv[1:7]; PORT = 8443; U = f'http://127.0.0.1:{PORT}'
F = S + '/t/pair/models/qwen4-35b.zdram'
p = subprocess.Popen([B + '/zerodram', 'serve', F, '--tied', '--port', str(PORT), '--power', 'full', *sys.argv[7:]], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=dict(os.environ, ZERODRAM_FOLDER=S + '/t/pair/models'))
def post(path, body):
    r = urllib.request.Request(U + path, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=200))
for _ in range(100):
    try: urllib.request.urlopen(U + '/health').read(); break
    except OSError: time.sleep(.2)
rows = []; T = float(os.environ.get('TEMP', '.6'))
try:
    for seed in range(1, int(N) + 1):
        t = time.time(); r = post('/v1/chat/completions', dict(messages=[dict(role='user', content=Q + "\n\nL'ultima riga della risposta deve essere: RISPOSTA: e il risultato.")], reasoning_effort='low', thinking_budget=int(BUD), temperature=T, top_p=.95, top_k=40, seed=seed, max_tokens=int(BUD) + 700, emoji=False, foreign=False, store=False))
        m = r['choices'][0]['message']; think, text = m.get('reasoning_content') or '', m['content'] or ''; last = text[text.rfind('RISPOSTA'):] if 'RISPOSTA' in text else ''
        rows.append(dict(seed=seed, think=think, text=text)); json.dump(rows, open(OUT, 'w'), ensure_ascii=False)
        print(seed, 'right' if re.search(r'(?<![\d,.])(' + RIGHT + r')(?!\d)', last) else 'WRONG', f'{time.time() - t:.0f} s', 'thoughts know it' if re.search(r'(?<![\d,.])(' + RIGHT + r')(?!\d)', think) else 'thoughts do not', repr(last[:60]), '| first words:', repr(text[:90]), flush=True)
finally:
    p.stdin.close(); p.wait(20)
