"""stress.py APP OUT: many messages in one conversation. env LIMIT_ tokens per answer, ROUNDS, BURST (so many at once in the middle), MODEL"""
import json, os, subprocess, sys
app, out = sys.argv[1:3]; env = os.environ
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
Q = ['Ciao! Dimmi in due frasi cosa fa il fegato.', 'E la bile a cosa serve?', 'Quanti litri di sangue ha un adulto?', 'Scrivi una lista di 5 frutti ricchi di vitamina C.', 'Quale di questi ne ha di più?', 'Traduci in inglese: domani vado al mare con mia sorella.',
     'Che differenza c\'è tra virus e batterio?', 'Fammi un esempio per ciascuno.', 'Qual è la capitale della Mongolia?', 'Spiega il teorema di Pitagora a un bambino.', 'Quanto fa 17 per 23?', 'E diviso 7, con due decimali?', 'Dammi un sinonimo di veloce.',
     'Scrivi una frase con quel sinonimo.', 'Cos\'è la fotosintesi, in breve?', 'Chi ha dipinto la Primavera?', 'In che anno circa?', 'Consigliami un film italiano degli anni 60.', 'Di cosa parla?', 'Riassumi in tre punti cosa ci siamo detti finora.'][:int(env.get('ROUNDS', 20))]
if env.get('LONG'): # every message brings a text with it
    text = open(S + '/t/read/pdf.txt').read(); k = int(env['LONG']); Q = [f'Appunti {i + 1}:\n{text[i * k:(i + 1) * k]}\n\nIn una frase: di cosa parlano?' for i in range(int(env.get('ROUNDS', 12)))]
if env.get('THINK'): pass
script = '''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.(); const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); });
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
const Q = %s, BURST = %s, out = [];
settings.think = false; settings.web = false; settings.max_tokens = %s;
for (let i = 0; i < 400 && !engine?.model; i++) { if (i === 3 && !engine?.opening) change({model: %s}); await new Promise(f => setTimeout(f, 100)); }
await pause(1500);
let worst = 0, last = performance.now(), gaps = []; const watch = () => { const t = performance.now(), d = t - last; if (d > worst) worst = d; if (d > 50) gaps.push(Math.round(d)); last = t; };
const HESITATE = @HESITATE@, say = async q => { if (HESITATE) { const at = q.lastIndexOf('\\n\\n'); $('text').value = q.slice(0, at + 2); $('text').oninput(); await pause(HESITATE * 1000); } $('text').value = q; $('text').oninput(); enter4 = performance.now(); $('ask').requestSubmit(); }; let enter4 = 0;
const begin = performance.now();
for (let i = 0; i < Q.length;) {
  let enter = 0; const some = BURST && i === 6 ? BURST : 1, before = talk ? path(talk).length : 0; worst = 0; gaps = []; last = performance.now();
  for (const q of Q.slice(i, i + some)) { await say(q); enter ||= enter4; await soon(); }
  let first = 0, n = null;
  for (;;) { await soon(); watch(); const now = [...live.keys()][0]; if (now && !n) n = now; if (n?.text && !first) first = performance.now() - enter; if (!live.size && !pressing && !(lines.get(talk) || []).length && first) break; if (performance.now() - enter > 60000) break; }
  const all = performance.now() - enter, way = path(talk), a = way.filter(o => o.role === 'assistant').slice(-some), e = await (await call('/engine')).json();
  out.push({i: i + some, first: +(first / 1000).toFixed(2), all: +(all / 1000).toFixed(1), tokens: a.map(o => o.use?.completion_tokens || 0).reduce((x, y) => x + y, 0), prompt: a.at(-1)?.use?.prompt_tokens, gap: Math.round(worst), gaps: gaps.length, memory: ['process', 'process_peak', 'weights_held', 'returned', 'conversations'].map(k => (e.memory[k] / 1e9).toFixed(2)).join(' ')});
  i += some;
  if ((performance.now() - begin) / 1000 > %s) break;
}
return JSON.stringify({out, last: path(talk).at(-1).text});''' % (json.dumps(Q), env.get('BURST', '4'), env.get('LIMIT_', '110'), json.dumps(env.get('MODEL', 'qwen4-35b.zdram')), env.get('MOST', '80'))
script = script.replace('@HESITATE@', env.get('HESITATE', '0'))
e = dict(os.environ, ZERODRAM_FOLDER=S + '/t/pict/models', ZERODRAM_CACHE=S + '/t/doc/cache')
p = subprocess.run(['perl', '-e', 'alarm %s; exec @ARGV' % env.get('ALARM', '112'), app + '/Contents/MacOS/ZeroDRAM', '--picture', out + '.png', script], capture_output=True, text=True, env=e)
try: r = json.loads(p.stdout)
except Exception: sys.exit('no result %d %s %s' % (p.returncode, p.stdout[-300:], p.stderr[-600:]))
for x in r['out']:
    print(f"message {x['i']:2}: first word {x['first']:5.2f} s, {x['tokens']:4} tokens in {x['all']:5.1f} s = {x['tokens'] / max(.01, x['all'] - x['first']):5.1f}/s, conversation {x['prompt']}, longest standstill of the page {x['gap']} ms ({x['gaps']} over 50)", '| own, peak, held, returned, chats GB:', x['memory'])
print(r['last'][:700])
