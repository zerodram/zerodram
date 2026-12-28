"""check.py BUILD QUESTION BUDGET...: is the answer after thoughts that were cut the one that the model gives to the same text when it reads it afresh?"""
import json, os, subprocess, sys, time, urllib.request
S = os.environ['S']; B = sys.argv[1]; PORT = 8443; U = f'http://127.0.0.1:{PORT}'
os.environ['ZERODRAM_LIBRARY'] = B + '/libzerodram.dylib'
import zerodram as zd
F = S + '/t/pair/models/qwen4-35b.zdram'
Q = sys.argv[2] + "\n\nScrivi l'ultima riga così: RISPOSTA: e il risultato."
p = subprocess.Popen([B + '/zerodram', 'serve', F, '--tied', '--port', str(PORT), '--power', 'full'], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=dict(os.environ, ZERODRAM_FOLDER=S + '/t/pair/models'))
def post(path, body):
    r = urllib.request.Request(U + path, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=200))
for _ in range(100):
    try: urllib.request.urlopen(U + '/health').read(); break
    except OSError: time.sleep(.2)
got = []
for b in sys.argv[3:]:
    r = post('/v1/chat/completions', dict(messages=[dict(role='user', content=Q)], reasoning_effort='low', thinking_budget=int(b), temperature=0, max_tokens=900, emoji=False, foreign=False, store=False))
    m = r['choices'][0]['message']; got.append((b, m.get('reasoning_content') or '', m['content'])); print('== server, budget', b, '\nTHOUGHTS …', got[-1][1][-420:], '\nANSWER', m['content'][-500:], flush=True)
p.stdin.close(); p.wait(20)
with zd.Model(F, 0, 0, int(8.59e9)) as m:
    base = [int(i) for i in m.chat([dict(role='user', content=Q)])]
    print('prompt ends with', repr(m.decode(base[-12:])))
    json.dump(got, open(S + '/t/brief/check.json', 'w'))
