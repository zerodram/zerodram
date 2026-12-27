"""torture.py APP OUT: many conversations at once, changes while the model writes, stops, queues. Prints numbers and every problem"""
import json, os, subprocess, sys
app, out = sys.argv[1:3]; env = os.environ
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
script = '''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.(); const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); });
let worst = 0, last = performance.now(), over = 0; const step = async () => { await soon(); const t = performance.now(), d = t - last; worst = Math.max(worst, d); over += d > 50; last = t; };
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await step(); };
const errors = []; window.addEventListener('error', e => errors.push(String(e.message))); window.addEventListener('unhandledrejection', e => errors.push('rejected: ' + String(e.reason?.message || e.reason)));
settings.think = false; settings.web = false; settings.max_tokens = 70; const out = [];
for (let i = 0; i < 400 && !engine?.model; i++) { if (i === 3 && !engine?.opening) change({model: 'qwen4-35b.zdram'}); await new Promise(f => setTimeout(f, 100)); }
await pause(1500);
const say = q => { $('text').value = q; $('text').oninput(); $('ask').requestSubmit(); }, idle = async most => { const t = performance.now(); while ((live.size || pressing || [...lines.values()].some(l => l.length)) && performance.now() - t < most) await step(); return live.size === 0; };
const phase = async (name, f) => { worst = over = 0; last = performance.now(); const t = performance.now(), n = await f(); const e = await (await call('/engine')).json(); out.push(`${name}: ${((performance.now() - t) / 1000).toFixed(1)} s, longest standstill ${Math.round(worst)} ms (${over} over 50), memory ${(e.memory.process / 1e9).toFixed(2)} peak ${(e.memory.process_peak / 1e9).toFixed(2)}, chats ${(e.memory.conversations / 1e9).toFixed(2)} GB${n ? ', ' + n : ''}`); };
const A = talk;
await phase('8 messages at once in one chat', async () => { for (let i = 0; i < 8; i++) { say(`Dimmi un fatto curioso sul numero ${i + 2}, in una frase.`); await step(); } const ok = await idle(45000), a = path(A).filter(o => o.role === 'assistant'); return `${a.length} answers, ${a.filter(o => o.text).length} with text, all done ${ok}`; });
const many = [];
await phase('6 chats writing at the same time', async () => { for (let i = 0; i < 6; i++) { select(fresh()); many.push(talk); say(`Chat ${i + 1}: scrivi due righe su ${['il mare', 'la luna', 'il ferro', 'le api', 'il caffè', 'la neve'][i]}.`); await pause(150); } for (let i = 0; i < 24; i++) { select(many[i % 6]); await pause(120); } const ok = await idle(45000); return `${many.filter(x => path(x).at(-1).role === 'assistant' && path(x).at(-1).text).length} of 6 with an answer, all done ${ok}`; });
await phase('10 times stop and ask again', async () => { select(fresh()); let cut = 0; for (let i = 0; i < 10; i++) { say(`Racconta la storia numero ${i + 1} di un gatto.`); await pause(350 + 60 * i); cut += stopping(); await pause(30); } const ok = await idle(20000), a = path(talk).filter(o => o.role === 'assistant'); return `${cut} stopped, ${a.length} answers, problems ${a.filter(o => o.problem).length}, all done ${ok}`; });
await phase('back to the first chat', async () => { select(A); for (const w of 'Qual era il primo numero di cui abbiamo'.split(' ')) { $('text').value += w + ' '; $('text').oninput(); await pause(300); } const t = performance.now(); say('Qual era il primo numero di cui abbiamo parlato?'); let first = 0; while (performance.now() - t < 20000) { await step(); const n = [...live.keys()][0]; if (n?.text) { first = performance.now() - t; break; } } await idle(15000); return `first word ${(first / 1000).toFixed(2)} s: ${path(A).at(-1).text.slice(0, 90)}`; });
await phase('30 changes of chat', async () => { for (let i = 0; i < 30; i++) { select([A, ...many][i % 7]); await pause(16); } });
const bad = [...talks.values?.() || talks].flatMap(x => Object.values(x.nodes)).filter(n => n.problem).map(n => JSON.stringify(n.problem).slice(0, 120));
return JSON.stringify({out, errors, bad});'''
e = dict(os.environ, ZERODRAM_FOLDER=S + '/t/pict/models', ZERODRAM_CACHE=S + '/t/doc/cache')
p = subprocess.run(['perl', '-e', 'alarm %s; exec @ARGV' % env.get('ALARM', '112'), app + '/Contents/MacOS/ZeroDRAM', '--picture', out + '.png', script], capture_output=True, text=True, env=e)
try: r = json.loads(p.stdout)
except Exception: sys.exit('no result %d %s %s' % (p.returncode, p.stdout[-300:], p.stderr[-600:]))
print('\n'.join(r['out'])); print('errors', r['errors'], 'problems', r['bad'])
