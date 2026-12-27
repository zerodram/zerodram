"""js.py APP FILES SCRIPT: runs a script in the page with some chosen files (kept). Prints what it returns."""
import os, subprocess, sys, tempfile
JS = '''let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 80 && !kept; i++) await new Promise(f => setTimeout(f, 50));
for (let i = 0; i < 100 && !engine; i++) await new Promise(f => setTimeout(f, 50));
const soon = () => new Promise(f => { const c = new MessageChannel(); c.port1.onmessage = f; c.port2.postMessage(0); });
''' + sys.argv[3]
with tempfile.TemporaryDirectory() as d:
    r = subprocess.run([sys.argv[1] + '/Contents/MacOS/ZeroDRAM', '--picture', d + '/p.png', JS], capture_output=True, text=True, timeout=100, env={**os.environ, 'ZERODRAM_OPEN': sys.argv[2].replace('|', '\n'), 'ZERODRAM_CACHE': d + '/c', 'ZERODRAM_FOLDER': d + '/m'})
    print(r.stdout.strip()[:3000] or r.stderr[:900])
