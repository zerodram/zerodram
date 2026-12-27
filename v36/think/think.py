"""think.py MODEL OUT [N]: whole thoughts at temperature 0. At line ends: how much the model wants to stop there. Where it could be made to stop, a copy
of the conversation writes the answer, so one run shows what every rule would have given."""
import json, os, re, sys, time, numpy as np, zerodram as zd
Q = [ # question, what must be in the answer
 ("Un treno parte alle 14:47 e arriva alle 9:12 del giorno dopo. Quanti minuti dura il viaggio?", r"1[.,']?105"),
 ("Quanti numeri interi da 1 a 1000 sono divisibili per 7 oppure per 11, ma non per entrambi?", r"\b208\b"),
 ("In un cortile ci sono galline e conigli: 47 teste e 128 zampe. Quanti sono i conigli?", r"\b17\b"),
 ("def f(n): return n if n < 2 else f(n-1) + 2*f(n-2)\nQuanto vale f(10)?", r"\b341\b"),
 ("Qual è la somma delle cifre di 2 elevato alla 50?", r"\b76\b"),
 ("Quanti anagrammi della parola BANANA non hanno due A vicine?", r"\b12\b"),
 ("Tre operai costruiscono 3 muri in 3 giorni. Quanti muri costruiscono 9 operai in 9 giorni?", r"\b27\b"),
 ("Un prezzo aumenta del 25%, poi cala del 20%, poi aumenta del 10% e alla fine è 132 euro. Quanto era all'inizio?", r"\b120\b"),
 ("Che giorno della settimana era il 29 febbraio 2000?", r"marted"),
 ("Quante coppie di interi positivi (x, y) risolvono 3x + 5y = 100?", r"\b(6|sei)\b"),
 ("Anna, Bruno, Carla e Dario fanno una gara. Carla arriva subito prima di Bruno. Anna non è prima né terza. Dario arriva prima di Carla. Chi arriva terzo?", r"Bruno"),
 ("Un rubinetto riempie una vasca in 6 ore e uno scarico la svuota in 9 ore. La vasca è già piena per un terzo. Con entrambi aperti, in quante ore si riempie?", r"\b12\b"),
 ("Quanto fa 7 elevato alla 100, modulo 13?", r"\b9\b"),
 ("Ho una moneta da 1, una da 2, una da 5 e una da 10 centesimi. Quante somme diverse posso formare usando almeno una moneta?", r"\b15\b"),
 ("In una classe di 40 studenti 25 studiano inglese, 18 francese e 7 nessuna delle due. Quanti le studiano entrambe?", r"\b10\b"),
 ("Con quanti zeri finisce 125 fattoriale?", r"\b31\b"),
 ("Vado a 60 km/h e torno per la stessa strada a 90 km/h. Qual è la velocità media di tutto il viaggio?", r"\b72\b"),
 ("Quanti quadrati di ogni grandezza ci sono in una griglia 6×6?", r"\b91\b"),
 ("2, 3, 5, 9, 17, ... Qual è l'ottavo numero di questa successione?", r"\b129\b"),
 ("Qual è la capitale dell'Australia, e perché non è Sydney?", r"Canberra"),
 ("Un astuccio e una penna costano insieme 11 euro. L'astuccio costa 10 euro più della penna. Quanto costa la penna?", r"0[.,]50|\b50 centesimi"),
 ("Se oggi è mercoledì, che giorno sarà fra 100 giorni?", r"venerd"),
 ("Scrivi in Python una funzione che dice se una parola è palindroma, ignorando maiuscole e spazi.", r"\[::-1\]|reversed|while|for "),
 ("Qual è la differenza tra mitosi e meiosi? Rispondi in tre righe.", r"(?s)(?=.*(aploid|quattro))(?=.*(due|diploid))"),
]
M, OUT = sys.argv[1:3]; most = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
BUDGET, WANT = (128, 256, 512, 1000), (.02, .1, .5)
zd.power('auto')
done = {json.loads(l)['q'] for l in open(OUT)} if os.path.exists(OUT) else set()
with zd.Model(M, None, 32, 8_590_000_000) as m:
    one = lambda t: int(m.encode(t, True)[0]); end = one('</think>'); stop = {one('<|im_end|>'), one('<|endoftext|>')}
    enc = lambda t, special=False: [int(i) for i in m.encode(t, special)]
    hint = enc('Considering the limited time by the user, I have to give the solution based on the thinking directly now.\n') + enc('</think>\n\n', True)
    def answer(s, ids, most=320):
        s = s.fork(); out = []; h = s.append(ids)
        for _ in range(most):
            t = int(m.select(h, 1)[0][0, 0])
            if t in stop: break
            out.append(t); h = s.append([t])
        s.close(); return m.decode(out)
    for q, right in Q:
        if q in done: continue
        text = m.decode([int(i) for i in m.chat([{'role': 'user', 'content': q}])]); text = text[:text.rindex('assistant\n') + 10] + '<think>\n'
        s = m.session(most + 1500); t0 = time.time(); h = s.append(enc(text, True)); out, ends, cuts, line = [], [], [], ''; owed = 0
        left, wants = list(BUDGET), list(WANT)
        for k in range(most):
            t = int(m.select(h, 1)[0][0, 0])
            if t == end: break
            out.append(t); piece = m.decode([t]); h = s.append([t])
            if piece.endswith('\n') and len(out) > 8:
                x = m.scores(h).ravel().astype('f8'); x -= x.max(); p = float(np.exp(x[end]) / np.exp(x).sum()); ends.append((len(out), round(p, 4)))
                t1 = time.time()
                if left and len(out) >= left[0]:
                    while left and len(out) >= left[0]: b = left.pop(0)
                    cuts.append(dict(kind='budget', at=len(out), rule=b, text=answer(s, hint)))
                if wants and p >= wants[0]:
                    while wants and p >= wants[0]: w = wants.pop(0)
                    cuts.append(dict(kind='want', at=len(out), rule=w, text=answer(s, enc('</think>\n\n', True))))
                owed += time.time() - t1
        whole = time.time() - t0 - owed
        final = answer(s, enc('</think>\n\n', True)) if len(out) < most else ''
        s.close()
        good = lambda x: bool(re.search(right, x[-700:] if len(x) > 700 and 'Python' not in q else x, re.I))
        for c in cuts: c['good'] = good(c['text'])
        r = dict(q=q, thoughts=len(out), ended=len(out) < most, good=good(final), final=final, seconds=round(whole, 1), ends=ends, cuts=cuts, words=m.decode(out))
        open(OUT, 'a').write(json.dumps(r, ensure_ascii=False) + '\n')
        print(f"{q[:44]!r:48} {len(out):5} {'' if r['ended'] else '…'} {'ok' if r['good'] else 'NO'} {whole:6.1f} s | " + ' '.join(f"{c['kind'][0]}{c['rule']}@{c['at']}{'+' if c['good'] else '-'}" for c in cuts), flush=True)
