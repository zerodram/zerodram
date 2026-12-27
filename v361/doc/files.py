"""files.py APP FILE...: how long the page takes for each file, and how much text it finds. Prints no contents."""
import json, os, subprocess, sys, tempfile
JS = '''picker.onchange = () => {}; let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 80 && !kept; i++) await new Promise(f => setTimeout(f, 50));
for (let i = 0; i < 100 && !engine; i++) await new Promise(f => setTimeout(f, 50));
const t0 = performance.now(); real(kept); const f = files[0]; let first = 0;
const soon = () => new Promise(f => { const c = new MessageChannel(); c.port1.onmessage = f; c.port2.postMessage(0); });
let rough = 0, every = 0, last = 0; while (!f.ready) { await soon(); if (!first && usable(f)) first = performance.now() - t0; const g = glimpses.get(f.list) || []; if (g.some(Boolean)) { last ||= performance.now() - t0; if (!every && Array.from({length: f.pages}, (_, i) => f.list[i] || g[i]).every(Boolean)) every = performance.now() - t0; } }
return JSON.stringify({usable: Math.round(first || performance.now() - t0), all: Math.round(performance.now() - t0), files: f.files, pages: f.pages, letters: sections(f).reduce((n, [, x]) => n + x.length, 0), empty: sections(f).filter(([, x]) => !x).length, error: f.error, rough: [Math.round(last), Math.round(every)], kinds: %s});'''
app = sys.argv[1]
for file in sys.argv[2:]:
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([app + '/Contents/MacOS/ZeroDRAM', '--picture', d + '/p.png', JS % ("sections(f).slice(1).map(([t, x]) => t.split('.').at(-1).slice(0, 6) + ':' + x.length).slice(0, 12).join(' ')" if os.environ.get('KINDS') else "''")], capture_output=True, text=True, timeout=100, env={**os.environ, 'ZERODRAM_OPEN': file, 'ZERODRAM_FOLDER': d + '/m', 'ZERODRAM_CACHE': d + '/c'})
        print(f'{os.path.getsize(file) / 1e6:7.1f} MB .{file.split(".")[-1]:6}', r.stdout.strip()[:600] or r.stderr[:300])
