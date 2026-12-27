"""understand.py MODEL TEXTFILE way...: the answers to questions about a document, read by the neural engine or by the processor alone"""
import http.client, json, os, socket, subprocess, sys, time
S = os.environ['S']
model, text = sys.argv[1], open(sys.argv[2]).read()
Q = ('Di che cosa parla questo documento? Rispondi in una frase.', 'Qual è il concetto più importante? Rispondi in una frase.')
for way in sys.argv[3:]:
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    p = subprocess.Popen([os.environ['ZERODRAM_PROGRAM'], 'serve', model, '--port', str(port), '--memory', '8590', '--power', os.environ.get('POWER', 'auto')] + (['--no-neural'] if way == 'processor' else []), stderr=subprocess.DEVNULL)
    while True:
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.02)
    for q in Q:
        t = time.time()
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=600)
        c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text + '\n\n' + q)], max_tokens=int(os.environ.get('MOST', '90')), temperature=0)), {'Content-Type': 'application/json'})
        j = json.loads(c.getresponse().read())
        print(f'{way} {time.time() - t:.1f} s {j["usage"]["prompt_tokens"]}:', j['choices'][0]['message']['content'].replace('\n', ' ')[:420], flush=True)
    p.terminate(); p.wait()
