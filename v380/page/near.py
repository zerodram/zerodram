"""near.py FILE OUT QUESTION...: which passages the page takes once more for a question about a file that has been read as a whole (no model)"""
import json, os, subprocess, sys
S = os.environ['S']; file, out, *Q = sys.argv[1:]
JS = '''const out = [], t0 = performance.now();
let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 100 && !kept; i++) await new Promise(f => setTimeout(f, 50));
for (let i = 0; i < 200 && !engine; i++) await new Promise(f => setTimeout(f, 50));
real(kept);
for (let i = 0; i < 400 && !(files.length && files.every(f => usable(f))); i++) await new Promise(f => setTimeout(f, 50));
const f = files[0], t1 = performance.now(); f.whole = true;
for (const q of %s) { const t = performance.now(), parts = await again([f], q, []); out.push({q, ms: performance.now() - t, tokens: load(parts), text: papers(parts), second: load(await again([f], q, parts))}); }
return JSON.stringify({open: t1 - t0, size: weigh([f]), passages: passages(f).length, far: far([f]), out});''' % json.dumps(Q)
r = subprocess.run(['perl', '-e', 'alarm 100; exec @ARGV', S + '/t/mega/app/ZeroDRAM.app/Contents/MacOS/ZeroDRAM', '--picture', S + '/t/mega/page/near.png', JS], capture_output=True, text=True,
                   env={**os.environ, 'ZERODRAM_OPEN': file, 'ZERODRAM_CACHE': S + '/t/small/cache-page', 'ZERODRAM_FOLDER': S + '/t/pair/models'})
open(out, 'w').write(r.stdout)
try: d = json.loads(r.stdout)
except Exception: sys.exit(r.stdout[:2000] + r.stderr[:2000])
print({k: v for k, v in d.items() if k != 'out'})
for o in d['out']: print(o['q'], '| %.0f ms, %d tokens, once more %d' % (o['ms'], o['tokens'], o['second']), '| archivist' if 'archivist' in o['text'] else '')
