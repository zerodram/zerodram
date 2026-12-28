"""long38.py BUILD TOKENS ANSWER [QUESTION]: one question about a long text through the server, which keeps readings; prints times. env MEMORY MB, SCOUT 0, POWER, TEXT (first token), MORE questions"""
import http.client, json, os, subprocess, sys, time, socket, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'; env0 = os.environ
build, N, A = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); Q = sys.argv[4:] or ['What does this text say about references, and which mistakes does it warn of? Give examples.']
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
env = dict(env0, ZERODRAM_CACHE=S + '/t/small/cache-mega', ZERODRAM_FOLDER=S + '/t/pair/models')
text = open(S + f'/t/mega/perl{N}.txt').read() if os.path.exists(S + f'/t/mega/perl{N}.txt') else None
if text is None:
    sys.path.insert(0, S + '/big/mega/python'); import zerodram as zd
    with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 1, 0, 1) as m: text = m.decode([int(i) for i in np.load(S + '/t/mega/perl.npy')[:N]])
    open(S + f'/t/mega/perl{N}.txt', 'w').write(text)
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', env0.get('POWER', 'auto'), '--readings', env0.get('READINGS', '14000')] + (['--memory', env0['MEMORY']] if env0.get('MEMORY') else []) + ([] if env0.get('SCOUT', '1') == '1' else ['--no-scout']) + env0.get('ARGS', '').split(), env=env, stderr=open(S + '/t/mega/long38.err', 'w'))
def call(path, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=3000)
    c.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
try:
    for _ in range(400):
        try: call('/health'); break
        except OSError: time.sleep(.05)
    e = call('/engine'); print('context', e['settings']['context'], 'of', e['settings']['longest'], 'degrees', heat(), flush=True)
    talk = [dict(role='user', content='Here is a text.\n\n' + text + '\n\n' + Q[0])]
    for i, q in enumerate(Q):
        if i: talk.append(dict(role='user', content=q))
        t = time.time(); r = call('/v1/chat/completions', dict(messages=talk, temperature=0, max_tokens=A, reasoning_effort='none', store=env0.get('STORE', '1') == '1')); t = time.time() - t
        if 'usage' not in r: print(r); break
        u = {**r['usage'], **r.get('zerodram', {})}; h = call('/health')['memory']; n = u['completion_tokens']; a = r['choices'][0]['message']; talk.append(dict(role='assistant', content=a['content']))
        print(f"{u['prompt_tokens']} tokens, {u['prompt_tokens_details']['cached_tokens']} known, first word {u['first_ms'] / 1e3:.2f} s, {n} words {(n - 1) / max(.001, (u['total_ms'] - u['first_ms']) / 1e3):.1f}/s, passes {u.get('passes')}, all {t:.1f} s, {heat()} degrees, process {h['process'] / 1e9:.2f} peak {h['process_peak'] / 1e9:.2f}, conversations {h['conversations'] / 1e9:.2f}, in files {h.get('conversations_on_disk', 0) / 1e9:.2f}", flush=True)
        print('   ', a['content'][:int(env0.get('SHOW', 300))].replace('\n', ' / '), flush=True)
    print(subprocess.run(['ls', '-la', S + '/t/small/cache-mega'], capture_output=True, text=True).stdout.strip().split('\n')[1:][:4])
finally:
    p.terminate(); p.wait()
