"""Pictures in the page: the model forgets them, the chat is opened again, a blind model goes on, a picture before the question is ready"""
import os, subprocess, sys, json
S = os.environ['S']; app = S + '/t/lag/app/ZeroDRAM.app/Contents/MacOS/ZeroDRAM'; files = sys.argv[1]; body = open(sys.argv[2]).read()
JS = '''const out = [], begin = performance.now(), note = (...x) => out.push([+((performance.now() - begin) / 1000).toFixed(2), ...x]);
let sleepers = []; window.frames2 = []; window.tock = () => { const q = sleepers; sleepers = []; q.forEach(f => f()); const t = performance.now(); if (t >= (window.due || 0)) { window.due = Math.max((window.due || t) + 16.7, t + 8); const f = window.frames2; window.frames2 = []; f.forEach(x => x(t)); } }; window.requestAnimationFrame = f => window.frames2.push(f); const soon = () => new Promise(f => sleepers.push(f));
const until = async (test, s = 60) => { for (const end = performance.now() + 1000 * s; !test();) { if (performance.now() > end) { note('TOO LATE', String(test)); return; } await soon(); } };
const pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click(); await until(() => kept, 5);
settings.think = false; settings.web = false; const say = s => { $('text').value = s; $('text').oninput(); }, last = () => path(talk).at(-1), over = () => until(() => live.size === 0 && !last()?.problem !== undefined, 80);
const was = window.fetch, calls = []; window.fetch = async (u, o) => { const r = await was(u, o); if (/completions|see/.test(u)) calls.push(u + ' ' + r.status); return r; };
const use = async name => { await until(() => engine, 10); if (engine?.model?.file !== name) change({model: name}); await until(() => engine?.model?.file === name && !engine.opening, 60); await until(() => stock, 10); };
try { ''' + body + ''' } catch (e) { note('ERROR', e.stack || String(e)); }
return JSON.stringify(out);'''
r = subprocess.run(['perl', '-e', 'alarm 112; exec @ARGV', app, '--picture', S + '/t/eye/work/page1.png', JS], capture_output=True, text=True, env={**os.environ, 'ZERODRAM_OPEN': files.replace('|', '\n'), 'ZERODRAM_CACHE': S + '/t/small/cache-eye', 'ZERODRAM_FOLDER': S + '/t/pair/models'})
try:
    for l in json.loads(r.stdout): print(*l)
except Exception: print(r.stdout[:3000], r.stderr[:2000])
