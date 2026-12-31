"""ZeroDRAM Code: the same question about code in a normal chat and in Code, each after a question of a chat has filled the memory.

    zerodram serve MODEL --port 47390 --memory 6000 &
    code.py 47390 OUT.json

First three questions of each kind teach the engine what they take. The answers must be the same, and the engine says how many
experts it read."""
import json
import sys
import time
import urllib.request

PORT, OUT = int(sys.argv[1]), sys.argv[2]
BASE = f'http://127.0.0.1:{PORT}'
IDLE = 20  # seconds in which somebody writes the question
results = {'learn': [], 'rounds': []}
counter = [0]


def post(path, body):
    r = urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=900)
    return r


def ask(text, mode, most):
    counter[0] += 1  # every request on its own, so nothing comes from the cache of another one
    body = dict(messages=[dict(role='user', content=text)], max_tokens=most, temperature=0, stream=True, store=False,
                stream_options=dict(include_usage=True), mode=mode, user=f'measure-{counter[0]}')
    start, first, words, usage, own = time.time(), None, [], None, None
    with post('/v1/chat/completions', body) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith('data: ') or line == 'data: [DONE]':
                continue
            j = json.loads(line[6:])
            if j.get('usage'):
                usage = j['usage']
            if j.get('zerodram'):
                own = j['zerodram']
            for c in j.get('choices', []):
                piece = (c.get('delta') or {}).get('content')
                if piece:
                    first = first or time.time()
                    words.append(piece)
    end = time.time()
    return dict(mode=mode, text=''.join(words), seconds=round(end - start, 2), first=round((first or end) - start, 2), usage=usage, zerodram=own)


def line(name, a):
    z = a['zerodram'] or {}
    tokens = (a['usage'] or {}).get('completion_tokens', 0)
    print(f"{name:28} {a['mode']:5} {a['seconds']:7.1f} s  first {a['first']:5.1f} s  {tokens:4} tokens  "
          f"{tokens / max(a['seconds'] - a['first'], 1e-3):5.2f} tok/s  experts {z.get('experts')} read {z.get('experts_read')} "
          f"{(z.get('bytes_read') or 0) / 1e9:.2f} GB", flush=True)


LEARN_CODE = ['Scrivi una funzione Python che conta le parole in un testo e restituisce le dieci più frequenti.',
              'Scrivi in JavaScript una funzione che controlla se una stringa è un indirizzo email valido.',
              'Scrivi una classe Python per una pila con push, pop e peek, con un piccolo esempio.']
LEARN_CHAT = ['Raccontami in breve la storia del Colosseo.', 'Quali sono i benefici di una passeggiata quotidiana?',
              'Dammi tre idee per una cena veloce con le verdure.']
ROUNDS = [('Spiegami perché il cielo è azzurro.', 'Scrivi una funzione Python che legge un file CSV e calcola la media di una colonna.',
           'Come si coltiva il basilico sul balcone?'),
          ('Chi era Leonardo da Vinci, in poche righe?', 'Scrivi in Python una funzione che trova i numeri primi fino a n con il crivello di Eratostene.',
           'Che differenza c\'è tra il tè verde e il tè nero?')]

for code, chat in zip(LEARN_CODE, LEARN_CHAT):  # what code and chats take on this computer
    for text, mode in (code, 'code'), (chat, 'chat'):
        a = ask(text, mode, 120)
        results['learn'].append(a)
        line('learn', a)

for i, (warm, code, warm2) in enumerate(ROUNDS):
    got = {}
    order = ('chat', 'code') if i % 2 == 0 else ('code', 'chat')
    for k, mode in enumerate(order):
        w = ask((warm, warm2)[k], 'chat', 120)  # the memory has the experts of chats
        line('  chat before', w)
        if mode == 'code':
            post('/engine/mode', {'mode': 'code'}).read()
        time.sleep(IDLE)
        got[mode] = ask(code, mode, 160)
        line(f'round {i + 1}', got[mode])
    same = got['chat']['text'] == got['code']['text']
    print(f'round {i + 1}: the same answer: {same}', flush=True)
    results['rounds'].append(dict(question=code, same=same, **got))

with open(OUT, 'w') as f:
    json.dump(results, f, indent=1, ensure_ascii=False)
