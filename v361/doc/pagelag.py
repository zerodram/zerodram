"""pagelag.py APP [CHATS MESSAGES]: how long the page stands still with long conversations. No model"""
import json, os, subprocess, sys
app = sys.argv[1]; chats, messages = (int(x) for x in (sys.argv[2:4] or (40, 30)))
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
script = r'''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.(); const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); });
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
await pause(800);
const part = i => [`## Punto ${i}\n\nLa **molecola** ha una struttura *aromatica* con \`C6H6\` e la formula $E = mc^2$; vedi anche $$\\int_0^1 x^2 dx = \\frac{1}{3}$$ e ancora testo che continua per qualche riga, per riempire il paragrafo con parole normali.`,
 `| Nome | Valore | Note |\n|---|---:|---|\n${Array.from({length: 12}, (_, k) => `| voce ${k} | ${k * i} | una nota breve con **grassetto** |`).join('\n')}`,
 `\`\`\`python\nfor i in range(${i}):\n    print("riga", i)  # commento\n    x = {"a": 1, "b": [1, 2, 3]}\n\`\`\``,
 Array.from({length: 8}, (_, k) => `- elemento ${k} con un po' di testo e un [link](https://example.com)`).join('\n')][i % 4];
const long = n => Array.from({length: n}, (_, i) => part(i)).join('\n\n');
const all = [];
for (let i = 0; i < CHATS; i++) { const x = fresh(); x.title = 'Chat ' + i; let up = 0; for (let k = 0; k < MESSAGES; k++) { const n = put(x, up, 'user', {}); n.text = 'Domanda ' + k; const a = put(x, n.id, 'assistant', {}); a.text = long(4 + k % 5); up = a.id; } x.at = up; talks.set(x.id, x); all.push(x); }
const out = [], stat = (name, t) => { t.sort((a, b) => a - b); out.push(`${name}: median ${t[t.length >> 1].toFixed(1)} ms, worst ${t.at(-1).toFixed(1)}`); };
const time = f => { const t = performance.now(); f(); document.body.offsetHeight; return performance.now() - t; };
let t = []; for (const x of all.slice(0, 12)) { t.push(time(() => select(x))); await soon(); } stat('open a chat for the first time', t);
t = []; for (const x of all.slice(0, 12)) { t.push(time(() => select(x))); await soon(); } stat('open it again', t);
t = []; for (let i = 0; i < 40; i++) { t.push(time(() => { $('text').value += 'parola '; $('text').oninput(); })); await soon(); } stat('a word in the field', t); $('text').value = '';
t = []; for (const w of ['c', 'ch', 'cha', 'chat', 'chat 1', 'molecola', 'zzz', '']) { t.push(time(() => { const f = $('find'); if (!f) return; f.value = w; f.oninput?.(); f.dispatchEvent(new Event('input')); })); await soon(); } stat('a letter in the search of chats', t);
t = []; for (let i = 0; i < 6; i++) { t.push(time(() => layout({side: i % 2 > 0}))); await soon(); } stat('the side bar comes and goes', t);
t = []; for (let i = 0; i < 6; i++) { t.push(time(() => { document.querySelector('main, #thread, .thread')?.scrollBy?.(0, 900); })); await soon(); } stat('scroll', t);
t = []; const n = path(talk).at(-1), text = long(24); live.set(n, {stop: new AbortController(), start: performance.now()}); for (let k = 0; k < text.length; k += 24) { n.text = text.slice(0, k); t.push(time(() => paint(n))); await soon(); } live.delete(n); stat('a long answer that grows', t);
return JSON.stringify(out);'''.replace('CHATS', str(chats)).replace('MESSAGES', str(messages))
e = dict(os.environ, ZERODRAM_FOLDER=S + '/t/none-models', ZERODRAM_CACHE=S + '/t/doc/cache')
os.makedirs(S + '/t/none-models', exist_ok=True)
p = subprocess.run(['perl', '-e', 'alarm 80; exec @ARGV', app + '/Contents/MacOS/ZeroDRAM', '--picture', S + '/t/doc/lag.png', script], capture_output=True, text=True, env=e)
try: print('\n'.join(json.loads(p.stdout)))
except Exception: print('no result', p.returncode, p.stdout[-400:], p.stderr[-900:])
