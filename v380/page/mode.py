"""mode.py APP FILE QUESTION...: the same, + in front of a question: think first, -: do not. When does the first sign of the answer come?"""
import json, os, subprocess, sys
S = os.environ['S']; app, file, *Q = sys.argv[1:]; cache = S + '/t/small/cache-whole'
JS = '''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.(); const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); });
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
const out = [], begin = performance.now(), note = (...x) => out.push([+((performance.now() - begin) / 1000).toFixed(2), ...x]);
let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 100 && !kept; i++) await new Promise(f => setTimeout(f, 50));
settings.think = false; settings.web = false;
for (let i = 0; i < 400 && !engine?.model; i++) { if (i === 3 && !engine?.opening) change({model: 'qwen4-35b.zdram'}); await new Promise(f => setTimeout(f, 100)); }
const was = window.fetch; window.fetch = async (u, o) => { const t = performance.now(), r = await was(u, o); if (/completions/.test(u)) { const b = JSON.parse(o.body); note('call', b.max_tokens, 'letters', o.body.length, b.max_tokens === 60 ? 'SYNONYMS' : ''); } return r; };
real(kept); while (!files.length || !files.every(f => usable(f))) await soon();
for (const f of files) f.whole = true; foresee();
for (;;) { await pause(200); const left = heavy(unread(files, seen(talk, talk.at, early?.parts))); if (!left && !early?.run) break; if (performance.now() - begin > 40000) { note('NOT READY', left); break; } }
note('read');
for (const mode of %s) {
  const q = mode.replace(/^[+-]/, ''); if (/^[+-]/.test(mode)) { settings.think = mode[0] === '+'; settings.deep = false; tell(); foresee(); note('thinking', settings.think); }
  $('text').focus(); const t0 = performance.now();
  for (const letter of q) { $('text').value += letter; $('text').oninput(); await pause(1000 / 7); }
  note('typed', q, JSON.stringify(early?.parts.filter(p => p.best).map(p => [p.ids?.length, !!p.again])), !!early?.run, 'words', early?.words);
  const enter = performance.now(), since = () => +((performance.now() - enter) / 1000).toFixed(2); $('ask').requestSubmit(); await soon();
  let n = null, spoken = 0, mused = 0; while (since() < 60) { n = [...live.keys()][0] || n; if (n?.thoughts && !mused) mused = since(); if (n?.text && !spoken) spoken = since(); if (n && !live.size) break; await soon(); }
  const up = path(talk).filter(o => o.role === 'user' && !o.hidden).at(-1);
  note('answer', JSON.stringify({thoughts: mused, first: spoken, all: since(), given: up.parts?.filter(p => p.best).map(p => [p.ids?.length, p.again ? 'again' : 'best']), text: up.parts?.filter(p => p.again).map(p => script(p.file, p.ids)[0].slice(0, 80))}), n?.text.slice(0, 500));
  await pause(1000);
}
return JSON.stringify(out);''' % json.dumps(Q)
r = subprocess.run(['perl', '-e', 'alarm 112; exec @ARGV', app + '/Contents/MacOS/ZeroDRAM', '--picture', S + '/t/mega/page/type.png', JS], capture_output=True, text=True, env={**os.environ, 'ZERODRAM_OPEN': file, 'ZERODRAM_CACHE': cache, 'ZERODRAM_FOLDER': S + '/t/pair/models'})
try:
    for l in json.loads(r.stdout): print(*l)
except Exception: print(r.returncode, r.stdout[:3000], r.stderr[:2000])
