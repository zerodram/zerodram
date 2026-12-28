"""ask.py APP QUESTION...: short questions typed into the real page, each in a chat of its own: how long after Enter the answer begins. env MODEL, SPEED (letters per second), PAUSE (seconds before Enter), WAIT (between the questions)"""
import json, os, subprocess, sys
S = os.environ['S']; app, *Q = sys.argv[1:]
JS = '''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.(); const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); });
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
const out = [], begin = performance.now(), note = (...x) => out.push([+((performance.now() - begin) / 1000).toFixed(2), ...x]);
settings.think = false; settings.web = false; settings.max_tokens = %d;
for (let i = 0; i < 400 && engine?.model?.file !== '%s'; i++) { if (i === 3 && !engine?.opening) change({model: '%s'}); await new Promise(f => setTimeout(f, 100)); }
const was = window.fetch; let calls = []; window.fetch = async (u, o) => { const t = performance.now(), r = await was(u, o); if (/completions/.test(u)) { const b = JSON.parse(o.body), k = calls.length; calls.push([b.max_tokens === 0 ? 'read' : 'answer', b.messages.at(-1).content.length, Math.round(t - typedAt)]); } return r; };
let typedAt = performance.now(); await pause(4000); note('ready', engine?.model?.file);
for (const q of %s) {
  $('new')?.click(); await pause(300); calls = []; typedAt = performance.now();
  $('text').focus(); for (const letter of q) { $('text').value += letter; $('text').oninput(); await pause(1000 / %s); }
  await pause(1000 * %s);
  const enter = performance.now(), since = () => +((performance.now() - enter) / 1000).toFixed(2); calls.push(['ENTER', q.length, Math.round(enter - typedAt)]); $('ask').requestSubmit(); await soon();
  let n = null, spoken = 0; while (since() < 40) { n = [...live.keys()][0] || n; if (n?.text && !spoken) spoken = since(); if (n && !live.size) break; await soon(); }
  note(JSON.stringify({first: spoken, all: since(), rate: n?.use && +(1000 * (n.use.completion_tokens - 1) / (n.use.total_ms - n.use.first_ms)).toFixed(1), cached: n?.use?.prompt_tokens_details?.cached_tokens, prompt: n?.use?.prompt_tokens, engine: n?.use?.first_ms}), JSON.stringify(calls), (n?.text || n?.problem || '').slice(0, 50).replaceAll('\\n', ' '));
  await pause(1000 * %s);
}
return JSON.stringify(out);''' % (int(os.environ.get('MAX', 60)), *[os.environ.get('MODEL', 'qwen4-35b') + '.zdram'] * 2, json.dumps(Q), os.environ.get('SPEED', '7'), os.environ.get('PAUSE', '0.2'), os.environ.get('WAIT', '4'))
r = subprocess.run(['perl', '-e', 'alarm 112; exec @ARGV', app + '/Contents/MacOS/ZeroDRAM', '--picture', S + '/t/mega/page/ask.png', JS], capture_output=True, text=True, env={**os.environ, 'ZERODRAM_CACHE': S + '/t/small/cache-page', 'ZERODRAM_FOLDER': os.environ.get('FOLDER', S + '/t/sieve/models')})
try:
    for l in json.loads(r.stdout): print(*l)
except Exception: print(r.returncode, r.stdout[:3000], r.stderr[:2000])
