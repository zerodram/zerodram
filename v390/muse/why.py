"""why.py MODEL.zdram TEXTS.npz: does the finished file of Muse work in the engine? The loss of a few sample texts, which the compression knows (1.7 to 1.9 on average), the prompt of a question, the words that come next with every word of the
vocabulary counted, and the same question to the server with and without the companions beside the file. Ends with 1 if no way answers it"""
import http.client, json, os, subprocess, sys, time
import numpy as np
import zerodram as zd
path, texts = sys.argv[1:3]; t0 = time.time(); z = np.load(texts)
def log(*x): print(f'{time.time() - t0:5.0f} s ', *x, flush=True)
log({k: (z[k].shape, str(z[k].dtype)) for k in z.files}); m = zd.Model(path); log(m.note)
def scores(h): x = np.asarray(m.scores(h), np.float64); x -= x.max(1, keepdims=True); return x - np.log(np.exp(x).sum(1, keepdims=True))
for t in ('The capital of France is', 'Perché il cielo è blu?'): i = m.encode(t); log(repr(t), list(map(int, i)), repr(m.decode(i)))
for r in (-1, -9, -17, -25):
    ids = [int(v) for v in z['train'][r][:96]]; s = m.session(256); h = zd.run([(s, ids)])[0]; p = scores(h[:-1]); nll = -p[np.arange(len(ids) - 1), ids[1:]]
    log(f'text {r}: loss {nll.mean():.2f}, first half {nll[:48].mean():.2f}, second half {nll[48:].mean():.2f}, right {np.mean(p.argmax(1) == ids[1:]):.2f}:', repr(m.decode_bytes(ids)[:160]))
def greedy(ids, many):
    s = m.session(512); h = s.append(np.array(ids)); out = []
    for k in range(many):
        p = scores(np.asarray(h)[None])[0]; o = np.argsort(-p)[:5]
        if not k: log('first word:', [(m.decode_bytes([int(i)]), round(float(np.exp(p[i])), 3)) for i in o])
        out.append(int(o[0])); h = s.append(np.array(out[-1:]))
    return m.decode_bytes(out).decode('utf-8', 'replace')
Q = 'What is the capital of France? Answer with one sentence.'; prompt = [int(v) for v in m.chat([dict(role='user', content=Q)])]; log('prompt', prompt, repr(m.decode_bytes(prompt)))
log('all words counted:', repr(greedy(prompt, 16))); log('no chat:', repr(greedy([int(v) for v in m.encode('The capital of France is')], 12))); del m
good = 0
for k, options in enumerate((['--no-sieve', '--no-scout'], ['--no-scout'], [])):
    p = subprocess.Popen([os.environ['ZERODRAM_PROGRAM'], 'serve', path, '--port', str(18200 + k), '--readings', '0', *options], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(240):
            try: c = http.client.HTTPConnection('127.0.0.1', 18200 + k, timeout=5); c.request('GET', '/health'); c.getresponse().read(); break
            except OSError: time.sleep(1)
        c = http.client.HTTPConnection('127.0.0.1', 18200 + k, timeout=600); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=Q)], temperature=0, max_tokens=24, reasoning_effort='none')), {'Content-Type': 'application/json'})
        a = json.loads(c.getresponse().read())['choices'][0]['message'].get('content') or ''; good += 'Paris' in a; log('server', *options, repr(a))
    finally: p.stdin.close(); p.terminate(); p.wait(60)
sys.exit(good < 3)
