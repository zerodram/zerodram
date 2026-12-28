"""Pictures of texts that I wrote, for a measure: how surprised is the model by the words that stand in a picture?"""
import json, subprocess, os, struct
T = {
 'lesson': ('Georgia', 15, 22, """Lezione 7 - Il calore specifico dei metalli
Un blocco di rame da 250 g viene scaldato fino a 96 °C e poi immerso in 400 g di acqua
a 18 °C. Dopo qualche minuto la temperatura si stabilizza a 22,1 °C.
Domande:
1. Quanto calore ha ceduto il blocco? Usa c = 4,186 J/(g K) per l'acqua.
2. Ricava il calore specifico del rame e confrontalo con il valore tabulato, 0,385 J/(g K).
3. Perché il risultato della prova è quasi sempre più piccolo di quello della tabella?
Suggerimento: una parte del calore scalda il recipiente e l'aria della stanza.
Consegna entro giovedì 23 ottobre, aula 3B, al professor Venturini."""),
 'log': ('Menlo', 13, 19, """[09:14:02] worker 3 started, queue length 118
[09:14:05] warning: cache miss ratio 0.37 above limit 0.25
[09:14:09] job 7741 done in 3.862 s (peak 512 MB)
[09:14:11] job 7742 failed: ENOSPC, retry 1 of 5 in 20 s
[09:14:31] job 7742 done in 4.120 s (peak 498 MB)
[09:14:40] flushed 2,304 rows to table orders_2031
[09:15:02] checkpoint 0x7f3a9c written, crc 5d41402a
[09:15:17] worker 3 idle, going to sleep for 60 s"""),
 'menu': ('Helvetica', 17, 27, """Trattoria del Porto - Menù del giorno
Zuppa di ceci e rosmarino  6,50
Tagliolini al limone con gamberi  13,00
Risotto allo zafferano e salsiccia  11,50
Orata al forno con patate  17,00
Insalata di finocchi e arance  5,80
Torta di mele della nonna  4,90
Coperto 1,50 - Chiuso il martedì"""),
 'letter': ('Times', 14, 20, """Dear Ms Halvorsen,
thank you for the samples that arrived on Tuesday. The third one, labelled K-88, broke when we
opened the box, so we measured only eleven of the twelve. Their mean density was 2.71 g/cm3 with
a spread of 0.04, which agrees with your certificate. Two pieces, K-81 and K-90, show fine cracks
near the edge; I have marked them on the attached drawing. Could you send us a replacement for the
broken one before the end of the month? We would also like to know which oil you used for cutting.
With kind regards,
Tobias Renner, Laboratory for Glass and Stone, room 214"""),
}
json.dump({k: v[3] for k, v in T.items()}, open('texts.json', 'w'), ensure_ascii=False)
esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;')
for k, (font, size, line, text) in T.items():
    n = text.split('\n'); w = int(max(len(x) for x in n) * size * (.62 if font == 'Menlo' else .5)) + 60; h = len(n) * line + 50; m = max(w, h)
    b = ''.join(f'<text x="30" y="{35 + i * line}" font-size="{size}">{esc(x)}</text>' for i, x in enumerate(n))
    open(k + '.svg', 'w').write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{m}" height="{m}" viewBox="0 0 {m} {m}" font-family="{font}"><rect width="{m}" height="{m}" fill="white"/>{b}</svg>')
    subprocess.run(['qlmanage', '-t', '-s', str(m), '-o', '.', k + '.svg'], capture_output=True); os.rename(k + '.svg.png', k + '.png'); subprocess.run(['sips', '-c', str(h), str(m), '--cropOffset', '1', '1', k + '.png', '--out', k + '.png'], capture_output=True)
    d = open(k + '.png', 'rb').read(); print(k, struct.unpack('>II', d[16:24]), 'letters', len(text))
