"""gen.py OUT: gpt-oss answers questions as in the app; tokens and inner states of every conversation go to OUT-k.npz"""
import http.client, json, os, subprocess, sys, time, socket, numpy as np
S = os.environ['S']; out = sys.argv[1]; tap = out + '.tap'; MOST = int(os.environ.get('MOST', 320))
Q = [('it', 'low', 'Spiegami in modo semplice che cos\'è la fotosintesi e perché è importante per la vita sulla Terra.'),
     ('it', 'low', 'Scrivi una breve storia per bambini su una volpe che ha paura del buio.'),
     ('it', 'none', 'Elenca dieci consigli pratici per studiare meglio per un esame universitario.'),
     ('it', 'low', 'Qual è la differenza tra mitosi e meiosi? Fammi una tabella.'),
     ('it', 'none', 'Riassumi in cinque punti le cause della prima guerra mondiale.'),
     ('it', 'low', 'Un treno parte alle 9:15 e viaggia a 80 km/h. Un secondo parte dalla stessa stazione alle 10:00 a 110 km/h. A che ora il secondo raggiunge il primo?'),
     ('en', 'low', 'Explain how a hash table works and when I should not use one.'),
     ('en', 'low', 'Write a Python function that parses a CSV file without any library and returns a list of dictionaries. Add a short test.'),
     ('en', 'none', 'Write an email to my landlord asking to fix the heating.'),
     ('en', 'low', 'Give me a two day itinerary for Lisbon in October.'),
     ('it', 'low', 'Scrivi in C una funzione che inverte una lista concatenata e spiegami ogni riga.'),
     ('it', 'none', 'Traduci in inglese: "Domani mattina devo andare in segreteria a consegnare i documenti per la borsa di studio, ma prima passo in biblioteca a restituire due libri."')]
if os.environ.get('ONLY'): Q = [Q[int(i)] for i in os.environ['ONLY'].split(',')]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
B = os.environ.get('B', S + '/t/draft/tap')
p = subprocess.Popen([B + '/zerodram', 'serve', S + '/t/oss/gpt-oss-20b.zdram', '--port', str(port), '--power', 'auto', '--tied', '--readings', '0', '--no-neural'], env=dict(os.environ, ZD_TAP=tap, ZERODRAM_LIBRARY=B + '/libzerodram.dylib', ZERODRAM_CACHE=S + '/t/small/cache-draft', ZERODRAM_FOLDER=S + '/t/pair/models'), stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
try:
    for _ in range(600):
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.05)
    at = 0; size = 10 * 2880
    tok = {}; st = {}
    for k, (lang, effort, q) in enumerate(Q):
        t = time.time(); c = http.client.HTTPConnection('127.0.0.1', port, timeout=100)
        c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=q)], max_tokens=MOST, temperature=.6, top_p=.95, top_k=40, seed=k, reasoning_effort=effort, store=False)), {'Content-Type': 'application/json'})
        d = json.loads(c.getresponse().read()); m = d['choices'][0]['message']; z = d.get('zerodram', {}); time.sleep(.2)
        with open(tap, 'rb') as f:
            f.seek(at); raw = f.read(); at = f.tell()
        i, last = 0, 0
        while i < len(raw):
            n, pos = np.frombuffer(raw, 'i4', 2, i); i += 8; ids = np.frombuffer(raw, 'i4', n, i); i += 4 * n; x = np.frombuffer(raw, 'f2', n * size, i).reshape(10, n, 2880); i += 2 * n * size
            for r in range(n): tok[pos + r] = int(ids[r]); st[pos + r] = x[:, r]
            last = pos + n
        n = d['usage']['prompt_tokens'] + d['usage']['completion_tokens']; n = min(n, last)
        np.savez(f'{out}-{k}.npz', ids=np.array([tok[i] for i in range(n)], 'i4'), prompt=d['usage']['prompt_tokens'], x=np.stack([st[i] for i in range(n)]))
        print(k, lang, effort, d['usage'], f'{time.time() - t:.1f} s', {a: z[a] for a in z if 'per_second' in a or 'draft' in a or 'guess' in a}, repr((m.get('content') or '')[:70]), flush=True)
finally: p.terminate(); p.wait(); os.path.exists(tap) and os.remove(tap)
