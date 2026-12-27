"""shelf.py MODEL TEXTFILE [auto|full]: a long document, asked twice by two runs of the program: how long until the first word?"""
import http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']
model, text, power = sys.argv[1], open(sys.argv[2]).read(), (sys.argv[3:] or ['auto'])[0]
cache = S + '/t/readings'
os.makedirs(cache, exist_ok=True)
for run, question in enumerate(('Di che cosa parla questo documento? Rispondi in una frase.', 'Qual è il concetto più importante? Rispondi in una frase.')):
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    t = time.time()
    p = subprocess.Popen([os.environ['ZERODRAM_PROGRAM'], 'serve', model, '--port', str(port), '--memory', os.environ.get('MEMORY', '8590'), '--readings', '4000', '--power', power],
                         stderr=subprocess.DEVNULL, env=dict(os.environ, ZERODRAM_CACHE=cache))
    while True:
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.02)
    print(f'run {run + 1}: open after {time.time() - t:.2f} s', end='  ', flush=True)
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=600)
    t = time.time()
    c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text + '\n\n' + question)], max_tokens=60, temperature=0, stream=True, stream_options=dict(include_usage=True))), {'Content-Type': 'application/json'})
    r, first, out, usage = c.getresponse(), 0, '', {}
    for line in r:
        if line.startswith(b'data: {'):
            j = json.loads(line[6:])
            usage = j.get('usage') or usage
            for x in j['choices']:
                w = x['delta'].get('content') or ''
                if w and not first: first = time.time() - t
                out += w
    print(f'first word {first:.2f} s, all {time.time() - t:.2f} s, tokens {usage.get("prompt_tokens")}, there already {usage.get("prompt_tokens_details", {}).get("cached_tokens")}')
    print('   ', out.replace('\n', ' ')[:230])
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=60); c.request('GET', '/engine'); e = json.loads(c.getresponse().read())
    print('    memory', e['memory']['process'] // 10**6, 'peak', e['memory']['process_peak'] // 10**6, 'on disk', e['readings'] // 10**6, 'MB')
    p.terminate(); p.wait()
