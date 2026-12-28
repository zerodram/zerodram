"""rate.py OUT: how likely are letters of other scripts in Italian answers, at each step, with the settings of the page (temperature .6, top_k 40, top_p .95)"""
import os
import sys, json, numpy as np, zerodram as zd
S = os.environ['S']
Q = ['Che cosa sono gli enhancer e come agiscono?', 'Spiegami la risonanza in chimica organica con un esempio.', 'Quali sono le cause della prima guerra mondiale?', 'Scrivi una mail al professore per chiedere un ricevimento.',
     'Come funziona la fotosintesi clorofilliana?', 'Che differenza c\'è tra mitosi e meiosi?', 'Dammi una ricetta per le lasagne al forno.', 'Spiegami il secondo principio della termodinamica in modo semplice.',
     'Quali vantaggi e svantaggi ha l\'energia nucleare?', 'Come si calcola il pH di una soluzione tampone?', 'Scrivi un breve racconto su un faro abbandonato.', 'Come posso organizzare lo studio per tre esami in un mese?']
def strange(s):
    return any(0x400 <= c < 0x530 or 0x590 <= c < 0x1100 or 0x1100 <= c < 0x1200 or 0x2E80 <= c < 0x3001 or 0x3005 <= c < 0xA000 or 0xA000 <= c < 0xD7B0 or 0xF900 <= c < 0xFB00 or 0xFB1D <= c < 0xFE00 or 0xFF66 <= c < 0xFFDD or 0x20000 <= c < 0x32000 for c in map(ord, s))
out = []; rng = np.random.default_rng(int(sys.argv[2]) if len(sys.argv) > 2 else 1); zd.power('auto')
with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 0, 0, int(8.59e9)) as m:
    cache = {}
    def odd(t):
        if t not in cache:
            b = m.decode([int(t)]); b = b.encode('utf-8', 'surrogateescape') if isinstance(b, str) else b
            s = b.decode('utf-8', 'ignore'); cache[t] = strange(s) or (0xE4 <= b[0] <= 0xED if len(b) in (1, 2) and b[0] >= 0xE0 else False)
        return cache[t]
    for q in Q:
        ids = [int(i) for i in m.chat([dict(role='user', content=q)])]; s = m.session(1024); h = s.append(ids); text = []; rows = []
        for step in range(420):
            k, v = m.select(np.asarray(h, np.float32).reshape(1, -1), 40, False); k, v = np.asarray(k).ravel(), np.asarray(v, float).ravel()
            p1 = np.exp(v - v.max()); p1 /= p1.sum(); p = np.exp((v - v.max()) / .6); p /= p.sum(); c = np.cumsum(p) - p; p = np.where(c < .95, p, 0); p /= p.sum()
            o = np.array([odd(int(t)) for t in k]); t = int(rng.choice(k, p=p)); f, f1 = float(p[o].sum()), float(p1[o].sum())
            if f1 > .001: rows.append((step, round(f, 4), round(f1, 4), m.decode([int(k[o][0])]), m.decode([int(k[0])]), bool(odd(t))))
            if t in (m.stop if hasattr(m, 'stop') else ()) or '<|im_end|>' in str(m.decode([t])): break
            text.append(t); h = s.append([t])
        s.close(); out.append(dict(q=q, n=len(text), rows=rows, text=m.decode(text)))
        print(len(text), 'words', len(rows), 'risky', round(sum(r[1] for r in rows), 3), 'expected slips', [r for r in rows if r[5]][:3], flush=True)
json.dump(out, open(sys.argv[1], 'w'), ensure_ascii=False)
n = sum(o['n'] for o in out); e = sum(r[1] for o in out for r in o['rows']); print(n, 'tokens', round(1000 * e / n, 3), 'slips expected per 1000')
