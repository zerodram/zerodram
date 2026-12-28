"""curve.py BUILD TOKENS ANSWER QUESTION...: a long text from nothing, and when how much of it was read. Then the questions, one after the other"""
import http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']; build, N, A, Q = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
cache = S + '/t/small/cache-curve'; text = open(S + f'/t/mega/perl{N}.txt').read()
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--readings', '20000', '--power', 'auto'], env=dict(os.environ, ZERODRAM_CACHE=cache, ZERODRAM_FOLDER=S + '/t/pair/models'), stderr=open(S + '/t/mega/curve.err', 'w'))
def call(path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=6000)
    c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'}); return c, c.getresponse()
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
try:
    for _ in range(400):
        try: call('/health')[1].read(); break
        except OSError: time.sleep(.05)
    talk = [dict(role='user', content='Here is a text.\n\n' + text + '\n\n' + Q[0])]
    for i, q in enumerate(Q):
        if i: talk.append(dict(role='user', content=q))
        t0 = time.time(); _, r = call('/v1/chat/completions', dict(messages=talk, temperature=0, max_tokens=A, reasoning_effort='none', stream=True, stream_options=dict(include_usage=True, include_progress=True)))
        said, first, usage, own, mark, last = '', None, {}, {}, 0, None
        for l in r:
            l = l.decode()
            if not l.startswith('data: {'): continue
            d = json.loads(l[6:]); t = time.time() - t0
            if d.get('progress'):
                last = d['progress']; done = last['done']
                if done >= mark: print(f"  read {done} of {last['total']} after {t:.0f} s, {heat()} degrees", flush=True); mark = (done // 65536 + 1) * 65536
            for c in d.get('choices', []):
                x = (c.get('delta') or {}).get('content') or ''
                if x and first is None: first = t
                said += x
            usage = d.get('usage') or usage; own = d.get('zerodram') or own
        n = usage.get('completion_tokens', 0); t = time.time() - t0; m = json.loads(call('/health')[1].read())['memory']
        print(f"{usage.get('prompt_tokens')} tokens, {usage.get('prompt_tokens_details', {}).get('cached_tokens')} known, first word {first or 0:.2f} s, {n} words {(n - 1) / max(.001, t - (first or 0)):.1f}/s, {heat()} degrees, memory", {k: (round(v / 1e9, 2) if isinstance(v, (int, float)) else v) for k, v in m.items()}, flush=True)
        print('  ', q, '\n   ->', said[:900].replace('\n', ' / '), flush=True); talk.append(dict(role='assistant', content=said))
    print(subprocess.run(['du', '-sm', cache], capture_output=True, text=True).stdout.split()[0], 'MB on the disk')
finally: p.terminate(); p.wait()
