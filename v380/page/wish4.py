"""wish.py: does the page know what somebody wants from a file? P: bit by bit, A: from all of it, -: a question for some passages, T: a translation"""
import json, os, re, subprocess
S = os.environ['S']; src = open(S + '/big/mega/src/page.inc').read()
a = src.index('const DOUBT = '); b = src.index('\n}\n', src.index('function wish(text)')) + 3
pages = re.search(r'^const PAGES = .*$', src, re.M).group(0)
T = [l.split(' ', 1) for l in '''
P Riassumi la relazione
P Fammi il riassunto di questa lezione
A Riassunto brevissimo del pdf
P Schematizza tutto
A Riassumi il libro in dieci righe
P elencami i concetti fondamentali del documento
P Quali sono i punti principali del testo?
P Potresti fare degli appunti da queste slide?
A Dammi un riassunto di circa 300 parole
P Summarize the attached report
P Outline this chapter
A Summarize this in three bullet points
T Voglio la traduzione del documento in tedesco
T traducimelo
T Please translate everything into English
A Generami venti flashcard
A fammi delle domande sul documento
A Quiz me on this
A Valuta questo tema
A Proofread this essay
- Riassumi la struttura del nucleosoma
- Riassumimi le leggi di Gay-Lussac
- Dimmi in poche parole cos'è il pH
- Qual è la sintesi della tesi di Darwin?
- Spiegami lo schema a pagina 4
- Fammi vedere come si calcola la resa
- Scrivi una lettera di presentazione
- Quanti esercizi ci sono nel capitolo?
- Come si fa la traduzione di una query in SQL?
- Descrivi l'esperimento di Griffith in cinque righe
- Fammi capire con un disegno la doppia elica
- What test did they use to compare the groups?
- Summarize the results of the second experiment
- Explain the notes on page 9
- Which sentence is the longest?
- Correggi la mia risposta: il fegato produce insulina
- Dammi la definizione di isomeria ottica
- Elenca tre reazioni di addizione
- Che cosa fa la ribonucleasi H?
- Ok, adesso passa al prossimo argomento
'''.strip().split('\n')]
js = pages + '\n' + src[a:b] + '''
const kind = t => { const w = wish(t); return !w ? '-' : w.parts === 2500 ? 'T' : w.parts ? 'P' : 'A'; };
const T = %s; let bad = 0; for (const [k, t] of T) { const now = kind(t); if (now !== k) { bad++; print(k + ' but ' + now + ': ' + t); } } print(bad + ' of ' + T.length + ' wrong');''' % json.dumps(T, ensure_ascii=False)
open(S + '/t/mega/page/wish4.js', 'w').write(js)
r = subprocess.run(['/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc', S + '/t/mega/page/wish4.js'], capture_output=True, text=True); print(r.stdout, r.stderr[:1000])
