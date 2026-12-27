"""doc.py APP FILE OUT WAIT QUESTION [QUESTION2 ..]: attaches a file in the real page, types a question like a person after WAIT seconds, and
measures until the first word. env MODEL, MODE (off|brief|deep), LIMIT seconds, RATE letters per second, PAUSE between questions, PARTS: stop after so many parts"""
import json, os, subprocess, sys, time
app, file, out, wait, *questions = sys.argv[1:]
env = os.environ
mode = env.get('MODE', 'off')
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
script = '''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.(); const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); });
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
const Q = %s, WAIT = %s, RATE = %s, LIMIT = %s, PAUSE = %s, PARTS = %s, out = [], begin = performance.now(), now = () => +((performance.now() - begin) / 1000).toFixed(2), note = (...x) => out.push([now(), ...x]);
let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 60 && !kept; i++) await new Promise(f => setTimeout(f, 50));
settings.think = %s; settings.deep = %s; settings.web = false;
for (let i = 0; i < 400 && !engine?.model; i++) { if (i === 3 && !engine?.opening) change({model: %s}); await new Promise(f => setTimeout(f, 100)); }
note('model open'); await pause(1500);
const spy = {}; const was = window.fetch; window.fetch = async (u, o) => { const b = o?.body && typeof o.body === 'string' ? JSON.parse(o.body) : null, t = now(); if (/completions|tokens/.test(u)) { const full = b.messages?.at(-1)?.content || '', last = full.length; if (/completions/.test(u)) { if (spy.text !== undefined && b.max_tokens !== 0) { let i = 0; while (i < full.length && full[i] === spy.text[i]) i++; note('same letters', i, 'of', spy.text.length, 'then read:', JSON.stringify(spy.text.slice(i, i + 50)), 'asked:', JSON.stringify(full.slice(i, i + 50))); } spy.text = full; } note('ask', u.split('/').pop(), b.max_tokens === 0 ? 'read' : b.known ? 'known' : b.max_tokens || 'answer', last, b.store === false ? 'no file' : ''); o.signal?.addEventListener('abort', () => note('aborted', t)); } return was(u, o); };
const watch = %s; if (watch) (async () => { for (;;) { const t = now(); try { const e = await (await call('/engine')).json(); note('state', JSON.stringify({...e.memory, read: e.work?.experts_read, written: e.work?.tokens})); } catch (x) {} await new Promise(f => setTimeout(f, watch * 1000)); } })();
const chose = performance.now(); real(kept); note('chosen');
while (!files.every(f => usable(f) || f.ready)) await soon(); note('usable', files.length + ' files', files.reduce((n, f) => n + (f.pages || 1), 0) + ' pages', weigh(files.filter(usable)) + ' tokens', files.filter(f => f.ready).length + ' ready'); const lastReady = (async () => { while (!files.every(f => f.ready)) await new Promise(f => setTimeout(f, 50)); note('all ready', weigh(files.filter(usable))); })();
await pause(WAIT * 1000);
for (const q of Q) {
  $('text').focus();
  for (const letter of q) { $('text').value += letter; $('text').oninput(); await pause(1000 / RATE); }
  { const ours = early?.x === talk && early.id === placed(talk), run = early?.run, fs = files.filter(usable), need = p => lacks(fs.length ? fs : early.old, $('text').value, seen(talk, talk.at, p), p) + 30; note('choice', ours, !!run?.text, run && run.size, run && lefts(run), run && need(run.parts), early && need(early.parts)); }
  note('typed', early?.parts.map(p => [p.ids?.length, !!p.best]), early?.run && [along(early.run), !!early.run.best]);
  const enter = performance.now(), since = () => +((performance.now() - enter) / 1000).toFixed(2); $('ask').requestSubmit(); await soon();
  let n = null, first = 0, spoken = 0, parts = 0; const seenNodes = new Set();
  while (since() < LIMIT) { const all = [...live.keys()]; if (all[0] && !seenNodes.has(all[0])) { seenNodes.add(all[0]); note('part', ++parts, 'after', since()); if (parts > PARTS) { stopping(); break; } } n = all[0] || n; if (n?.thoughts && !first) first = since(); if (n?.text && !spoken) spoken = since(); if (!live.size && !pressing) { await pause(1200); if (!live.size) break; } await pause(20); }
  const way = path(talk), up = way.filter(o => o.role === 'user' && !o.hidden).at(-1);
  note('answer', {enter: 0, thoughts: first, words: spoken, all: since(), parts, given: up.parts?.map(p => [p.file?.name || 'chat', p.ids?.length || p.keys.length, p.best ? 'best' : 'order', p.file ? spans(titles(p)) : '']), use: n?.use, text: way.slice(way.indexOf(up) + 1).filter(o => o.role === 'assistant').map(o => o.text).join('\\n\\n=====\\n\\n'), note: up.note || '', problem: n?.problem});
  await pause(PAUSE * 1000);
}
await new Promise(f => setTimeout(f, 700)); return JSON.stringify({out, page: document.body.innerText.slice(0, 20000)});''' % (json.dumps(questions), wait, env.get('RATE', '7'), env.get('LIMIT', '80'), env.get('PAUSE', '1'), env.get('PARTS', '9'),
  'false' if mode == 'off' else 'true', 'true' if mode == 'deep' else 'false', json.dumps(env.get('MODEL', 'qwen4-35b.zdram')), env.get('WATCH', '0'))
e = dict(os.environ, ZERODRAM_FOLDER=env.get('FOLDER', S + '/t/pict/models'), ZERODRAM_CACHE=env.get('CACHE', S + '/t/doc/cache'), ZERODRAM_OPEN=file.replace('|', '\n'))
p = subprocess.run(['perl', '-e', 'alarm %s; exec @ARGV' % env.get('ALARM', '112'), app + '/Contents/MacOS/ZeroDRAM', '--picture', out + '.png', script], capture_output=True, text=True, env=e)
open(out + '.json', 'w').write(p.stdout); open(out + '.err', 'w').write(p.stderr)
try:
    r = json.loads(p.stdout)
except Exception:
    sys.exit('no result %d %s %s' % (p.returncode, p.stdout[-600:], p.stderr[-600:]))
for t, *x in r['out']:
    if x[0] == 'answer': print(t, json.dumps({k: v for k, v in x[1].items() if k != 'text'}, ensure_ascii=False)[:900]); open(out + '.txt', 'a').write(x[1]['text'] + '\n\n#################\n\n')
    else: print(t, *x)
