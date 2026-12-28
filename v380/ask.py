"""ask.py BUILD TOKENS ANSWER QUESTION...: every question alone after the same text (nothing is kept). env as long38.py"""
import http.client, json, os, subprocess, sys, time, socket
S = os.environ['S']; env0 = os.environ
build, N, A, Q = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
text = open(S + f'/t/mega/perl{N}.txt').read()
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', env0.get('POWER', 'auto'), '--readings', '20000'] + env0.get('ARGS', '').split(), env=dict(env0, ZERODRAM_CACHE=S + '/t/small/cache-mega', ZERODRAM_FOLDER=S + '/t/pair/models'), stderr=open(S + '/t/mega/ask.err', 'w'))
def call(path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=3000)
    c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
try:
    for _ in range(400):
        try: call('/health'); break
        except OSError: time.sleep(.05)
    near = {o['q']: o['text'] for o in json.load(open(env0['NEAR']))['out']} if env0.get('NEAR') else {}
    for q in Q or list(near):
        t = time.time(); r = call('/v1/chat/completions', dict(messages=[dict(role='user', content='Here is a text.\n\n' + text + '\n\n' + near.get(q, '') + q)], temperature=0, max_tokens=A, reasoning_effort=env0.get('EFFORT', 'none'), store=False))
        u = {**r['usage'], **r.get('zerodram', {})}; n = u['completion_tokens']; m = r['choices'][0]['message']
        print(f"{u['prompt_tokens']} tokens, {u['prompt_tokens_details']['cached_tokens']} known, first word {u['first_ms'] / 1e3:.2f} s, {n} words {(n - 1) / max(.001, (u['total_ms'] - u['first_ms']) / 1e3):.1f}/s", flush=True)
        if m.get('reasoning_content'): print('   THOUGHTS', m['reasoning_content'][:1200].replace('\n', ' / '))
        print('  ', q, '\n   ->', (m['content'] or '')[:700].replace('\n', ' / '), flush=True)
finally: p.terminate(); p.wait()
