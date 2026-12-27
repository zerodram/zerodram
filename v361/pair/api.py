"""api.py BUILD POWER TOKENS WITH: the same answers from a cold start through the server, with (1) or without (0) the scout"""
import http.client, json, os, subprocess, sys, time
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
build, power, tokens, have = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
import socket
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
env = dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache', ZERODRAM_FOLDER=S + '/t/pair/models')
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', power] + ([] if have else ['--no-scout']), env=env, stderr=subprocess.PIPE)
def call(path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=300)
    c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
for _ in range(300):
    try: call('/health'); break
    except OSError: time.sleep(.05)
Q = ['Spiegami in modo chiaro come funziona il fegato e perché è importante.', 'Scrivi una funzione Python che ordina una lista con merge sort, poi spiegala.', 'Raccontami una storia su un faro e il suo guardiano.']
total = [0, 0., 0.]; texts = []
for i, q in enumerate(Q):
    if os.environ.get('ONLY') and str(i) not in os.environ['ONLY']: continue
    a = call('/engine')['work']; t = time.time()
    r = call('/v1/chat/completions', dict(messages=[dict(role='user', content=q)], temperature=.6, top_p=.95, seed=i + 1, max_tokens=tokens, thinking_budget=0))
    t = time.time() - t; e = call('/engine'); b = e['work']; n = r['usage']['completion_tokens']; j = (b['millijoules'] - a['millijoules']) / 1e3
    texts.append(r['choices'][0]['message']['content']); total[0] += n; total[1] += t; total[2] += j
    heat = subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
    print(f"{n} tokens in {t:.1f} s = {n / t:.1f}/s, {j / n:.3f} J, passes {b['passes'] - a['passes']}, guesses {b['guessed'] - a['guessed'] + b['drafted'] - a['drafted'] if 0 else b['guessed'] - a['guessed']}, right {b['right'] - a['right']}, read {(b['experts_read'] - a['experts_read']) / n:.1f}, {heat} degrees, memory {e['memory']['process'] / 1e9:.2f} returned {e['memory'].get('returned', 0) / 1e9:.2f}, waits {e['work'].get('waits', -1)}", flush=True)
print(f'ALL {"with" if have else "without"}: {total[0]} tokens, {total[0] / total[1]:.2f}/s, {total[2] / total[0]:.3f} J per token, program {e["memory"]["process"] / 1e9:.2f} GB, peak {e["memory"]["process_peak"] / 1e9:.2f}')
open(S + f'/t/pair/text{have}.json', 'w').write(json.dumps(texts)); p.terminate(); p.wait()
