import json, os, subprocess, sys, tempfile
JS = '''let kept = null; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 80 && !kept; i++) await new Promise(f => setTimeout(f, 50));
const f = kept[0], out = [], at = async (n, g) => { const t = performance.now(); await g(); out.push(n + ' ' + (performance.now() - t).toFixed(1)); };
await at('slice', () => f.slice(0, 512).arrayBuffer()); await at('slice again', () => f.slice(0, 512).arrayBuffer()); await at('whole', () => f.arrayBuffer()); await at('whole again', () => f.arrayBuffer());
await at('text', () => f.text()); await at('new', () => new File([new Uint8Array(99)], 'x').arrayBuffer()); await at('response', () => new Response(f).arrayBuffer());
await at('filereader', () => new Promise(d => { const r = new FileReader(); r.onload = d; r.readAsArrayBuffer(f); })); await at('small zip', async () => unzip(await inside(f)));
await at('chosen', () => chosen()); await at('buttons', () => buttons());
return JSON.stringify(out);'''
with tempfile.TemporaryDirectory() as d:
    r = subprocess.run([sys.argv[1] + '/Contents/MacOS/ZeroDRAM', '--picture', d + '/p.png', JS], capture_output=True, text=True, timeout=60, env={**os.environ, 'ZERODRAM_OPEN': sys.argv[2], 'ZERODRAM_FOLDER': d + '/m'})
    print(r.stdout.strip() or r.stderr[:400])
