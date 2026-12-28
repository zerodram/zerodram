"""wish.py: does the page know what somebody wants from a file? P: bit by bit, A: from all of it, -: a question for some passages, T: a translation"""
import json, os, re, subprocess
S = os.environ['S']; src = open(S + '/big/mega/src/page.inc').read()
a = src.index('const DOUBT = '); b = src.index('\n}\n', src.index('function wish(text)')) + 3
pages = re.search(r'^const PAGES = .*$', src, re.M).group(0)
T = [l.split(' ', 1) for l in '''
A Riassumimelo in quattro punti
P Fai un riassunto completo della dispensa
P puoi schematizzare il contenuto?
A Sintetizza in massimo cento parole
P Mi serve un riassunto dettagliato di tutto
A Fammi un riassunto rapido del file
P Riassumi entrambi i documenti
P Fammi una mappa concettuale del testo
A Riassumi la lettera in due frasi
P Can you summarize this for me?
A Summarize in one paragraph
A Short summary please
P Make study notes from this pdf
T Traducilo in inglese per favore
T Mi traduci questa lettera?
T Can you translate the document to French?
A Fammi un quiz di quindici domande
A Dammi cinque domande a scelta multipla
A Mettimi alla prova con delle domande
A Correggi i refusi
A Che ne pensi della tesi?
A Dammi un parere sul testo
- Riassumi quello che hai appena detto
- Riassumi le differenze tra RNA e DNA
- Riassumi la vita di Mendel
- Fammi un riassunto del metabolismo dei grassi in cinque punti
- In tre frasi, che cos'è un enzima?
- Spiega in due righe la teoria di Lewis
- Dimmi tre esempi di alcoli
- Come avviene la sintesi del glicogeno?
- La sintesi di Fischer a che cosa serve?
- In quali appunti si parla di tautomeria?
- Che cosa significa traduzione in biologia?
- Traduci in inglese il termine "legame a ponte"
- Fammi una domanda difficile sul ciclo di Calvin
- Commenta la reazione a pagina 7
- Correggi il mio ragionamento: l'entropia diminuisce sempre
- Che voto prende chi sbaglia due domande?
- Analizza le cause della prima guerra mondiale
- Scrivi il codice Python per ordinare una lista
- Scrivi un tema sulla libertà
- Fammi un elenco delle proteine istoniche
- Quali sono i punti di fusione?
- What are the key enzymes?
- Explain in simple words what a catalyst does
- Summarize the role of ATP
- Translate "chromatin" into Italian
- Give me three examples of isomers
- Write a short story about a cat
- Who is the author of the report?
- What do you think is the most likely exam question?
- Test the hypothesis with these numbers
- Quanto misura un paragrafo di solito?
- Sì, grazie
- Rifallo più corto
'''.strip().split('\n')]
js = pages + '\n' + src[a:b] + '''
const kind = t => { const w = wish(t); return !w ? '-' : w.parts === 2500 ? 'T' : w.parts ? 'P' : 'A'; };
const T = %s; let bad = 0; for (const [k, t] of T) { const now = kind(t); if (now !== k) { bad++; print(k + ' but ' + now + ': ' + t); } } print(bad + ' of ' + T.length + ' wrong');''' % json.dumps(T, ensure_ascii=False)
open(S + '/t/mega/page/wish3.js', 'w').write(js)
r = subprocess.run(['/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc', S + '/t/mega/page/wish3.js'], capture_output=True, text=True); print(r.stdout, r.stderr[:1000])
