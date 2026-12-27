"""multi.py APP FILE|FILE...: several files chosen together: when each one can be used and when it is ready. env MODEL=1: with the model open, and it reads ahead. Prints no contents."""
import json, os, subprocess, sys, tempfile
JS = '''let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 80 && !kept; i++) await new Promise(f => setTimeout(f, 50));
const soon = () => new Promise(f => { const c = new MessageChannel(); c.port1.onmessage = f; c.port2.postMessage(0); });
settings.think = false; settings.web = false;
for (let i = 0; i < 400 && !(%s ? engine?.model : engine); i++) { if (%s && i === 3 && !engine?.opening) change({model: 'qwen4-35b.zdram'}); await new Promise(f => setTimeout(f, 100)); }
const p0 = performance.now(); while (performance.now() - p0 < 1500) await soon();
const t0 = performance.now(); real(kept); const all = [...files], out = all.map(() => [0, 0]); let worst = 0, last = performance.now(), sendable = 0;
while (!all.every(f => f.ready)) { await soon(); const t = performance.now(); worst = Math.max(worst, t - last); last = t; all.forEach((f, i) => { if (!out[i][0] && usable(f)) out[i][0] = Math.round(t - t0); if (!out[i][1] && f.ready) out[i][1] = Math.round(t - t0); }); if (!sendable && all.every(f => f.ready || usable(f))) sendable = Math.round(t - t0); if (t - t0 > 60000) break; }
all.forEach((f, i) => { if (!out[i][1]) out[i][1] = Math.round(performance.now() - t0); });
return JSON.stringify({sendable, all: Math.round(performance.now() - t0), worst: Math.round(worst), files: all.length, pages: all.reduce((n, f) => n + (f.pages || 0), 0), tokens: weigh(all.filter(usable)), errors: all.filter(f => f.error).length, each: out.map(x => x.join('-')).join(' ')});''' % ((('true' if os.environ.get('MODEL') else 'false'),) * 2)
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
with tempfile.TemporaryDirectory() as d:
    r = subprocess.run([sys.argv[1] + '/Contents/MacOS/ZeroDRAM', '--picture', d + '/p.png', JS], capture_output=True, text=True, timeout=100, env={**os.environ, 'ZERODRAM_OPEN': sys.argv[2].replace('|', '\n'), 'ZERODRAM_CACHE': d + '/c', 'ZERODRAM_FOLDER': S + '/t/pict/models' if os.environ.get('MODEL') else d + '/m'})
    print(r.stdout.strip()[:1500] or r.stderr[:600])
