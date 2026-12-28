"""whole.py APP FILE OUT QUESTION...: attach a long text in the real page, press "read all", wait, then type questions. env LIMIT seconds for the reading, FRESH=1: no saved readings"""
import json, os, shutil, subprocess, sys
S = os.environ['S']; app, file, out, *Q = sys.argv[1:]; cache = S + '/t/small/cache-whole'
if os.environ.get('FRESH'): shutil.rmtree(cache, ignore_errors=True)
JS = '''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.(); const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); });
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
const out = [], begin = performance.now(), note = (...x) => out.push([+((performance.now() - begin) / 1000).toFixed(1), ...x]);
let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 100 && !kept; i++) await new Promise(f => setTimeout(f, 50));
settings.think = false; settings.web = false;
for (let i = 0; i < 400 && !engine?.model; i++) { if (i === 3 && !engine?.opening) change({model: 'qwen4-35b.zdram'}); await new Promise(f => setTimeout(f, 100)); }
note('model open', engine.settings.context); real(kept);
while (!files.length || !files.every(f => usable(f))) await soon();
await pause(300); buttons(); note('usable', weigh(files), 'hint:', $('hint').innerText, '|', $('hint').querySelector('button')?.title);
await pause(3000); $('hint').querySelector('button')?.click(); note('pressed'); let said = -1e9; const chipText = () => document.querySelector('.file')?.innerText.replace(/\\s+/g, ' ');
for (;;) { await pause(500); const left = heavy(unread(files, seen(talk, talk.at, early?.parts))); if (performance.now() - said > 20000) { said = performance.now(); note('left', left, chipText(), 'rate', Math.round(early?.rate || 0)); } if (!left && !early?.run) break; if (performance.now() - begin > 1000 * %s) { note('NOT READY'); break; } }
note('read', chipText(), 'rate', Math.round(early?.rate || 0));
for (const q of %s) {
  $('text').focus();
  for (const letter of q) { $('text').value += letter; $('text').oninput(); await pause(1000 / 7); }
  note('typed', early?.parts.map(p => [p.ids?.length, p.again ? 'again' : p.best ? 'best' : 'order']), !!early?.run);
  const enter = performance.now(), since = () => +((performance.now() - enter) / 1000).toFixed(2); $('ask').requestSubmit(); await soon();
  let n = null, spoken = 0; while (since() < 60) { n = [...live.keys()][0] || n; if (n?.text && !spoken) spoken = since(); if (n && !live.size) break; await soon(); }
  const up = path(talk).filter(o => o.role === 'user' && !o.hidden).at(-1);
  note('answer', JSON.stringify({first: spoken, all: since(), given: up.parts?.map(p => [p.ids?.length, p.again ? 'again' : p.best ? 'best' : 'order']), usage: n?.usage && {in: n.usage.prompt_tokens, known: n.usage.prompt_tokens_details?.cached_tokens, out: n.usage.completion_tokens}, problem: n?.problem}), n?.text.slice(0, 600));
  await pause(1500);
}
return JSON.stringify(out);''' % (os.environ.get('LIMIT', '300'), json.dumps(Q))
r = subprocess.run(['perl', '-e', 'alarm %d; exec @ARGV' % (int(os.environ.get('LIMIT', '300')) + 150), app + '/Contents/MacOS/ZeroDRAM', '--picture', out + '.png', JS], capture_output=True, text=True, env={**os.environ, 'ZERODRAM_OPEN': file, 'ZERODRAM_CACHE': cache, 'ZERODRAM_FOLDER': S + '/t/pair/models'})
open(out + '.json', 'w').write(r.stdout); open(out + '.err', 'w').write(r.stderr)
try:
    for l in json.loads(r.stdout): print(*l)
except Exception: print(r.returncode, r.stdout[:3000], r.stderr[:2000])
