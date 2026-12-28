"""wish.py: does the page know what somebody wants from a file? P: bit by bit, A: from all of it, -: a question for some passages, T: a translation"""
import json, os, re, subprocess
S = os.environ['S']; src = open(S + '/big/mega/src/page.inc').read()
a = src.index('const DOUBT = '); b = src.index('\n}\n', src.index('function wish(text)')) + 3
pages = re.search(r'^const PAGES = .*$', src, re.M).group(0)
T = [l.split(' ', 1) for l in '''
P Riassumi questo documento
P riassumilo
P Fammi un riassunto dettagliato
P Mi fai il riassunto del testo?
A Fammi un riassunto breve
A Riassumilo in 5 punti
A riassunto in poche righe
P Fammi una sintesi
P Fai una sintesi completa del documento
P Puoi farmi una sintesi di tutto il pdf?
P Mi serve una sintesi del libro
A Fammi una breve sintesi
- Come si prepara un etere con la sintesi di Williamson?
- Spiegami la sintesi di Williamson
- Come avviene la sintesi proteica?
- Sintesi proteica: come funziona?
- Scrivi la sintesi dell'aspirina
- Quali sono i passaggi della sintesi?
- Che cos'è la sintesi del DNA?
- Fai una sintesi della fotosintesi
- Proponi una sintesi per il 2-bromobutano
P Fammi uno schema
P Fammi uno schema di tutto
P Crea uno schema del documento per studiare
P Schematizza il testo
- Fammi uno schema della reazione SN2
- Spiegami lo schema a pagina 5
- Qual è lo schema generale della sostituzione nucleofila?
P Scrivimi degli appunti completi
P Fammi gli appunti
P appunti
- Dagli appunti che ti ho dato, spiegami gli enantiomeri
- Negli appunti come è definito un nucleofilo?
- Cosa dicono gli appunti della SN1?
P Quali sono i punti principali?
P Elenca i punti chiave
P Spiegami tutto il documento
P Spiegami bene tutto
- Spiegami bene la differenza tra SN1 e SN2
T Traduci in inglese
T Traducilo in italiano
T Puoi tradurre questo testo in inglese?
T Fammi la traduzione in italiano
T Mi fai la traduzione?
T Translate this into Italian
T Can you translate the document to English?
- Come avviene la traduzione dell'mRNA?
- Che differenza c'è tra trascrizione e traduzione?
- What is translation in protein synthesis?
- How do ribosomes translate mRNA?
- Dove avviene la traduzione?
A Fammi 10 domande su cui esercitarmi
A Fammi delle domande
A Fammi un quiz
A Crea delle flashcard
A Prepara un test a risposta multipla
A Genera 20 domande a scelta multipla
A Interrogami
A Make me a quiz
A Write 10 questions about the text
A Fammi degli esercizi simili
- Rispondi a queste domande: 1) Che cos'è un enantiomero? 2) Che cos'è un nucleofilo?
- Che cos'è il test di Tollens?
- A che cosa serve il saggio di Lucas, è un test per gli alcoli?
- Come si risolvono gli esercizi di stereochimica?
- Answer these questions: what is a hash? what is a list?
P Summarize this
P Summarise the document
P Give me a detailed summary
A Give me a short summary
A Summarize it in 3 sentences
P Write study notes
P Make an outline
P What are the key points?
P Explain everything
- The text contains two notes for the archivist. What do they say, word for word?
- What does the note at the end say?
- How does the author summarise the experiment of Pavlov?
- Riassumi il capitolo 3
- Fammi un riassunto sulla stereochimica
- Come si sintetizza l'aspirina?
- Come si sintetizzano gli eteri?
P Sintetizza il documento
P Sintetizza
- Che cosa succede all'alchene?
- Chi ha scritto questo libro?
- Di cosa parla?
P Riassumimi tutto il pdf
P riasumi il documento
P fammi il riasunto
P fai un riassunto di tutto in modo lineare
P Puoi riassumere il file?
P mi riassumi sto documento
P Riassunto completo per l'esame
- riassumi la parte sugli alcheni
- riassumi gli alcheni
- fammi un riassunto degli alcoli
P Fai un riassunto a punti
P Fammi un riassunto di ogni capitolo
P fammi uno schema riassuntivo
P crea degli appunti a partire dal pdf
P Fammi una mappa concettuale
- fammi una mappa concettuale sugli acidi
- Quali sono i punti principali della SN2?
- che cosa è una sintesi?
- come funziona la sintesi di Strecker?
- mi spieghi la sintesi malonica?
- Elenca le sintesi degli eteri
- fammi vedere la sintesi degli eteri
- Scrivi il meccanismo della sintesi di Williamson
T traduci tutto in italiano
T traducimi il pdf
T me lo traduci in italiano?
T Traduzione in italiano
- traduci la parola "enantiomer"
- come si traduce enantiomer?
- Che cosa vuol dire translation?
A fammi qualche domanda
A Fammi un test sul documento
A fammi un quiz su tutto
- fammi un quiz sugli alcheni
- fammi 5 esercizi sulla SN2
- ho una domanda: cos'è un enantiomero?
- una domanda: che cos'è il pKa?
- Domanda: cos'è il pKa?
- Domande: 1) cos'è un acido? 2) cos'è una base?
- What is this document about?
- What does the text say about wantarray?
- Give me an example of a closure
- Write a summary of chapter 3
P write a summary of the whole book
P summary
A tl;dr
P Estrai i concetti chiave
P Quali sono i concetti chiave?
P dimmi le cose più importanti
- Qual è il concetto chiave della risonanza?
A dammi 3 punti chiave
P Spiegami questo pdf
P Spiegami tutto dall'inizio
- Spiegami questa reazione
- Spiegami tutte le reazioni degli alcheni
P puoi riassumermi questo documento in modo completo e lineare
P fammi un riassunto di questo pdf , senza tralasciare nulla
P allora riassumi tutto per bene
A Analizza questo documento
A puoi analizzare questo file?
- Analizza la reazione a pagina 3
- Analizza il meccanismo della SN1
A Correggi il testo
- Perché si dice che la sintesi è regioselettiva?
- Quando si usa la sintesi di Gabriel?
- disegna lo schema della sintesi
- Qual è il prodotto della sintesi di Fischer?
- La sintesi di Williamson è una SN2?
- la traduzione avviene nei ribosomi?
- Make a list of all functions that read files
- Dammi la formula dell'acido acetico
- Fammi un esempio di composto meso
- Fammi una tabella con le proprietà degli alcheni
- Scrivi una funzione che ordina una lista
- Crea una tabella con i reagenti
P Fammi un riassunto schematico
P Vorrei un riassunto ben fatto
P riassumi per favore
P Riassumi ciò che è importante
P Riassumi chimica organica
A Chiedimi 10 domande sul testo
A Ask me questions about the text
P Come mi riassumeresti il documento?
- Chi ha scoperto la sintesi dell'urea?
- Cos'è una sintesi asimmetrica?
- Perché la sintesi di Williamson fallisce con gli alogenuri terziari?
- E la sintesi dei nitrili?
- Che appunti ci sono sulla SN1?
- Scrivi una mail al professore per chiedere gli appunti
- Voglio capire la traduzione del mRNA
- Mi serve sapere come si fa la sintesi del nylon
- Vorrei che mi spiegassi lo schema retrosintetico
- Preparami all'esame
'''.strip().split('\n')]
js = pages + '\n' + src[a:b] + '''
const kind = t => { const w = wish(t); return !w ? '-' : w.parts === 2500 ? 'T' : w.parts ? 'P' : 'A'; };
const T = %s; let bad = 0; for (const [k, t] of T) { const now = kind(t); if (now !== k) { bad++; print(k + ' but ' + now + ': ' + t); } } print(bad + ' of ' + T.length + ' wrong');''' % json.dumps(T, ensure_ascii=False)
open(S + '/t/mega/page/wish.js', 'w').write(js)
r = subprocess.run(['/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc', S + '/t/mega/page/wish.js'], capture_output=True, text=True); print(r.stdout, r.stderr[:1000])
