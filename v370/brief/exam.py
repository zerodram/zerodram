"""exam.py PROGRAM OUT BUDGET... : questions with known answers and brief thoughts. First with the largest budget; the others only where it makes a difference"""
import subprocess, os, sys, json, time, re, urllib.request
S = os.environ['S']; PORT = 8442; U = f'http://127.0.0.1:{PORT}'; prog, out = sys.argv[1], sys.argv[2]; budgets = sorted((int(x) for x in sys.argv[3:]), reverse=True)
if subprocess.run(['pgrep', '-f', '^/Applications/ZeroDRAM.app/Contents/MacOS'], capture_output=True).returncode == 0: sys.exit('the app of the user is open')
Q = [("Se ho 3 mele e ne mangio 2, poi ne compro il doppio di quelle rimaste, quante ne ho?", '3'), ("Un treno parte alle 9:40 e arriva alle 13:05. Fa 287 km. Qual è la velocità media in km/h?", '84'), ("Qual è il pH di una soluzione 0,1 M di acido acetico (Ka = 1,8e-5)?", '2[,.]8[78]'),
     ("Un gas ideale a 300 K occupa 2 L a 1 atm. Viene compresso reversibilmente e isotermicamente a 0,5 L. Quanti joule di lavoro vengono fatti sul gas?", '28[01]'), ("Quanti stereoisomeri ha il 2,3-diclorobutano?", '3'), ("In una stanza ci sono 5 persone e ognuna stringe la mano a tutte le altre una volta. Quante strette di mano?", '10'),
     ("Ho 100 euro, spendo il 20%, poi del resto il 25%, poi guadagno 10 euro. Quanto ho?", '70'), ("In quanti modi si possono anagrammare le lettere della parola MAMMA?", '10'), ("Qual è la somma dei numeri primi minori di 30?", '129'), ("Una vasca si riempie con un rubinetto in 6 ore e con un altro in 3 ore. Con tutti e due aperti, in quante ore?", '2'),
     ("Quanti grammi di NaCl servono per 250 mL di soluzione 0,4 M? (58,44 g/mol)", '5[,.]8'), ("Un corpo cade da 45 m (g = 10 m/s²). Dopo quanti secondi tocca terra?", '3'), ("Quanti elettroni pi greco ha il naftalene?", '10'), ("Qual è il grado di insaturazione di C8H8O?", '5'), ("Trova x: 3^(2x-1) = 243", '3'),
     ("Qual è la probabilità di ottenere almeno un 6 lanciando due dadi? Dai la frazione.", '11/36|11}{36'), ("Un rettangolo ha perimetro 34 e area 60. Quanto è lunga la diagonale?", '13'), ("Marco ha il doppio degli anni che aveva Luca quando Marco aveva gli anni che Luca ha adesso. La somma delle loro età è 49. Quanti anni ha Marco?", '28'),
     ("Quante volte compare la cifra 7 scrivendo i numeri da 1 a 100?", '20'), ("Mescolo 100 mL di HCl 0,2 M con 300 mL di HCl 0,1 M. Qual è la concentrazione finale?", '0[,.]125'), ("Una lumaca sale un muro di 10 m: di giorno sale 3 m, di notte scivola giù di 2 m. In quale giorno arriva in cima?", '8'),
     ("Un isotopo ha tempo di dimezzamento di 8 giorni. Di 80 mg quanti ne restano dopo 24 giorni?", '10'), ("Quanti idrogeni ha la molecola dell'1-metilcicloesene?", '12'), ("Qual è il determinante della matrice [[2,1,3],[0,4,1],[5,2,0]]?", '[-−–] ?59'), ("Un numero di due cifre ha la somma delle cifre uguale a 11, e scambiando le cifre aumenta di 27. Qual è?", '47'), ("Qual è l'ultima cifra di 7^2026?", '9')]
p = subprocess.Popen([prog, 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--tied', '--port', str(PORT), '--power', 'auto'], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=dict(os.environ, ZERODRAM_FOLDER=S + '/t/pair/models'))
rows = []
def ask(i, budget):
    t0 = time.time(); r = urllib.request.Request(U + '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=Q[i][0] + "\n\nL'ultima riga della risposta deve essere: RISPOSTA: e il risultato.")], stream=True, temperature=.6, top_p=.95, top_k=40, seed=i + 1, max_tokens=budget + 900, thinking_budget=budget, reasoning_effort='low', emoji=False, stream_options=dict(include_usage=True))).encode(), {'Content-Type': 'application/json'}); think = text = ''; use = first = None
    with urllib.request.urlopen(r, timeout=300) as f:
        for l in f:
            if l.startswith(b'data: {'):
                j = json.loads(l[6:]); use = j.get('usage') or use
                for c in j.get('choices', []):
                    d = c['delta']; think += d.get('reasoning_content') or ''; text += d.get('content') or ''
                    if d.get('content') and first is None: first = time.time() - t0
    last = text[text.rfind('RISPOSTA'):] if 'RISPOSTA' in text else ''; ok = bool(re.search(r'(?<![\d,.])(' + Q[i][1] + r')(?!\d)', last))
    rows.append(dict(i=i, budget=budget, ok=ok, think=think, text=text, tokens=use and use['completion_tokens'], first=first, all=time.time() - t0)); print(f"{i:2} budget {budget}: {'right' if ok else 'WRONG'} | thoughts {len(think)} letters, answer after {first and round(first, 1)} s, all {time.time() - t0:.1f} | {last[:70]!r}", flush=True)
    json.dump(rows, open(out, 'w'), ensure_ascii=False); return rows[-1]
try:
    for _ in range(300):
        try: urllib.request.urlopen(U + '/health', timeout=2); break
        except Exception: time.sleep(.1)
    import http.client
    count = lambda s: len(json.loads(urllib.request.urlopen(urllib.request.Request(U + '/engine/tokens', json.dumps(dict(texts=[s])).encode(), {'Content-Type': 'application/json'})).read())['tokens']) if s else 0
    for i in range(len(Q)):
        a = ask(i, budgets[0])
        for b in budgets[1:]:
            if len(a['think']) > b * 2.6: ask(i, b)
    for b in budgets: r = {x['i']: x for x in rows if x['budget'] == budgets[0]}; r.update({x['i']: x for x in rows if x['budget'] == b}); v = list(r.values()); print(f"budget {b}: {sum(x['ok'] for x in v)} of {len(v)} right, the answer begins after {sum(x['first'] or x['all'] for x in v) / len(v):.1f} s on average, worst {max(x['first'] or x['all'] for x in v):.1f}")
finally:
    p.stdin.close()
    try: p.wait(10)
    except subprocess.TimeoutExpired: p.kill()
