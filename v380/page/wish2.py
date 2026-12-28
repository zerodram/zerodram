"""wish.py: does the page know what somebody wants from a file? P: bit by bit, A: from all of it, -: a question for some passages, T: a translation"""
import json, os, re, subprocess
S = os.environ['S']; src = open(S + '/big/mega/src/page.inc').read()
a = src.index('const DOUBT = '); b = src.index('\n}\n', src.index('function wish(text)')) + 3
pages = re.search(r'^const PAGES = .*$', src, re.M).group(0)
T = [l.split(' ', 1) for l in '''
A Riassumi in tre frasi
A Riassumi tutto in due righe
A riassumi in dieci punti
A Dimmi in cinque righe di cosa parla
P mi riassumi il pdf per favore
P Puoi riassumere questi appunti?
P riassunto
P Riassumi bene tutto quanto
A Un riassunto veloce
P Fammi uno schema per ripassare
P Prepara degli appunti ordinati da questo file
P schema riassuntivo
P Mi puoi fare un riassunto per l'esame di domani?
A fammi un breve riassunto di massimo 200 parole
P Summarise this paper
A Summarize the document in five sentences
A give me a two-line summary
A Give me the gist in one paragraph
P Write a detailed summary of the whole file
T Traducimi tutto in inglese
T traduci in italiano
T Puoi tradurre il documento in spagnolo?
T Translate this into Italian
A Fammi dieci domande di verifica
A Creami un quiz a risposta multipla
A Interrogami
A Preparami un test su tutto il programma
A Che voto daresti a questo tema?
A Correggi gli errori di grammatica
A Cosa ne pensi di questo testo?
- Riassumi il capitolo 3
- Riassumi la parte sugli enzimi
- Riassumi la fotosintesi
- riassumimi il ciclo di Krebs in tre frasi
- Fammi uno schema del ciclo dell'acido citrico
- Fammi un riassunto della replicazione del DNA
- Fammi un esempio di legame idrogeno
- Che differenza c'è tra trascrizione e traduzione?
- Dove avviene la sintesi dei lipidi?
- spiega la sintesi degli acidi grassi
- Quali sono i passaggi della sintesi del paracetamolo?
- Cosa dicono gli appunti sulla cromatografia?
- Traduci la parola enhancer
- Come si traduce promoter?
- Che cos'è un test di Fisher?
- Quando si usa il test del chi quadro?
- Fammi due domande sulla glicolisi
- Analizza la figura 5
- Commenta il grafico a pagina 12
- Correggi questa frase: he go to school
- Qual è la domanda più probabile all'esame sul lac operon?
- Elenca gli enzimi citati
- Quante pagine ha il documento?
- Chi ha scritto queste dispense?
- Give me an example of a missense mutation
- What does the summary at the end say about costs?
- Translate the word "Zwischenprodukt"
- Explain the synthesis of aspirin step by step
- Which tests were used in the study?
- Is there a review of the literature in it?
- Fai il punto sulle differenze tra mitosi e meiosi
- Mi aiuti a capire la regolazione genica?
- Fammi capire il test di Benedict
- Scrivimi una mail per il professore
- Continua
- Spiegalo con parole più semplici
'''.strip().split('\n')]
js = pages + '\n' + src[a:b] + '''
const kind = t => { const w = wish(t); return !w ? '-' : w.parts === 2500 ? 'T' : w.parts ? 'P' : 'A'; };
const T = %s; let bad = 0; for (const [k, t] of T) { const now = kind(t); if (now !== k) { bad++; print(k + ' but ' + now + ': ' + t); } } print(bad + ' of ' + T.length + ' wrong');''' % json.dumps(T, ensure_ascii=False)
open(S + '/t/mega/page/wish2.js', 'w').write(js)
r = subprocess.run(['/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc', S + '/t/mega/page/wish2.js'], capture_output=True, text=True); print(r.stdout, r.stderr[:1000])
