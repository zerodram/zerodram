"""fill.py: puts the numbers of million524.jsonl into the documents of the tree, once"""
import json, os, sys
S = os.environ['S']; sys.path.insert(0, S + '/t'); from edit import F
T = S + '/big/mega/'
L = [json.loads(l) for l in open(S + '/t/mega/million524.jsonl')]
head, marks, asked = L[0], [x for x in L if 'read' in x], [x for x in L if 'question' in x]
near = lambda n: min(marks, key=lambda x: abs(x['read'] - n))
all_s = asked[0]['first_s']; second = 1458.34; million = all_s + second
clock = lambda s: f'{int(round(s)) // 60}:{int(round(s)) % 60:02}'
m32, m131, m262 = near(32768), near(131072), near(262144)
print('32k', m32, '131k', m131, '262k', m262, '524k', all_s, 'million', million, clock(million)); print([(a['first_s'], a['tokens_per_second'], a['memory']) for a in asked])
if len(sys.argv) < 2: raise SystemExit
number = lambda n: f'{n:,}'
f = F(T + 'docs/results.md')
i = f.s.index('**Very long conversations.**'); j = f.s.index('## Shorter thoughts')
text = open(S + '/t/mega/results380.md').read()
rate = [a['tokens_per_second'] for a in asked]
rows = {
        'ROW131': f"{number(m131['read'])} | {clock(m131['seconds'])} | 0.7 to 1 s | 20 to 23 | 1.1 GB | 8.6 GB",
        'ROW524': f"{number(asked[0]['prompt'])} | {clock(all_s)} | 1.1 to 1.3 s | 10 to 20 | {asked[-1]['memory']['conversations_on_disk'] / 1e9:.1f} GB | {asked[-1]['memory']['process_peak'] / 1e9:.1f} GB",
        'ROW1M': f"1,045,093 | {clock(million)} | 1.4 to 1.9 s | 13 to 21 | 10.6 GB | 8.7 GB"}
for k, v in rows.items(): assert text.count('| @' + k + '@ |') == 1; text = text.replace('| @' + k + '@ |', '| ' + v + ' |')
text = text.replace('@HALF@', number(round(all_s)))
assert '@' not in text, text[text.index('@') - 60:text.index('@') + 60]
f.s = f.s[:i] + text.rstrip() + '\n\n' + f.s[j:]; f.w()
half, whole = round(all_s / 60), round(million / 60)
f = F(T + 'README.md')
f.ch("exact numbers as the processor ([measured](docs/results.md#long-texts)). `--no-neural` switches it off.\n", f"""exact numbers as the processor ([measured](docs/results.md#long-texts)). `--no-neural` switches it off.

**A chat with Qwen4 can have a million tokens**, about 1,900 pages, in the same memory. Only an index of a long conversation stays there. The rest lies in an
encrypted file, and for every word the program reads the few hundred places in it that it needs. On the same MacBook Air 524,288 tokens were read in {half}
minutes and a million in {whole}, once. After that an answer begins within two seconds and comes with 13 to 21 tokens per second
([measured](docs/results.md#long-texts), [how it works](docs/architecture.md#9-a-million-tokens-the-old-part-in-a-file-page-by-page)).
""")
f.ch("It also sees\nphotos, charts, drawings and the figures in a PDF.", "It also sees\nphotos, charts, drawings and the figures in a PDF, and a chat can have a million tokens."); f.w()
f = F(T + 'README.it.md')
f.ch("esatti almeno quanto il processore ([misure](docs/results.md#long-texts)). `--no-neural` lo spegne.\n", f"""esatti almeno quanto il processore ([misure](docs/results.md#long-texts)). `--no-neural` lo spegne.

**Una chat con Qwen4 può avere un milione di token**, circa 1.900 pagine, nella stessa memoria. Lì resta solo un indice della conversazione. Il resto sta in un
file cifrato, e per ogni parola il programma ne legge i pochi punti che gli servono. Sullo stesso MacBook Air 524.288 token sono stati letti in {half}
minuti e un milione in {whole}, una volta sola. Dopo, una risposta comincia entro due secondi e arriva a 13-21 token al secondo
([misure](docs/results.md#long-texts), [come funziona](docs/architecture.md#9-a-million-tokens-the-old-part-in-a-file-page-by-page)).
""")
f.ch("Vede anche foto, grafici, disegni e le figure dentro un PDF.\n", "Vede anche foto, grafici, disegni e le figure dentro un PDF, e una chat può avere un milione di token.\n"); f.w()
p = S + '/release380.md'; s = open(p).read()
for a, b in (('{{FIRST}}', '1.4 to 1.9'), ('{{READ131}}', f"{round(m131['seconds'] / 60)} minutes"), ('{{READ524}}', f'{half} minutes'), ('{{READ1M}}', f'{whole} minutes'),
             ('{{LEAST}}', 'with a limit of 2 GB a conversation can have 28,640 tokens instead of 10,784, with 3 GB 483,296 instead of 74,528, from 4 GB on a million')):
    assert s.count(a) == 1, a; s = s.replace(a, b)
open(p, 'w').write(s)
it = lambda s: f'{s}'.replace('.', ',')
p = S + '/t/rel380/folder/RAPPORTO-3.8.0.md'; s = open(p).read()
for a, b in (('{{A131}}', f"{round(m131['seconds'] / 60)} minuti"), ('{{A524}}', f'{half} minuti'), ('{{F524}}', '1,1–1,3 s'),
             ('{{A1M}}', f'{whole} minuti'), ('{{F1M}}', '1,4–1,9 s')):
    assert s.count(a) == 1, a; s = s.replace(a, b)
open(p, 'w').write(s)
with open(T + 'results/raw/mac-million-v3.8.0.jsonl', 'x') as f: f.write(open(S + '/t/mega/million524.jsonl').read() + open(S + '/t/mega/raw1m.jsonl').read())
print('filled')
