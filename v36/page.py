"""page.py APP MODEL QUESTIONFILE OUT [deep]: one whole answer in the real page, with thoughts; the text goes to OUT.json, the picture to OUT.png"""
import json, os, subprocess, sys, time
app, model, question, out = sys.argv[1:5]
deep = 'deep' in sys.argv[5:]; off = 'off' in sys.argv[5:]
script = '''const wait = ms => new Promise(f => setTimeout(f, ms)); await wait(800); await change({model: %s}); for (let i = 0; i < 100 && !engine?.model; i++) await wait(200);
settings.think = %s; settings.deep = %s; const t0 = Date.now(); let first = 0, spoken = 0;
layout({engine: true}); $('text').value = %s; $('ask').requestSubmit?.(); await wait(1500);
for (let i = 0; i < 2400 && live.size; i++) { const n = [...live.keys()][0]; if (n?.thoughts && !first) first = Date.now() - t0; if (n?.text && !spoken) spoken = Date.now() - t0; await wait(250); }
const all = Date.now() - t0; await wait(700); return JSON.stringify({first, spoken, all, page: document.body.innerText});''' % (json.dumps(model), 'false' if off else 'true', 'true' if deep else 'false', json.dumps(open(question).read()))
env = dict(os.environ, ZERODRAM_FOLDER=os.environ.get('FOLDER', os.path.dirname(os.path.abspath(__file__)) + '/models'))
t = time.time()
p = subprocess.run([app + '/Contents/MacOS/ZeroDRAM', '--picture', out + '.png', script], capture_output=True, text=True, env=env)
open(out + '.json', 'w').write(p.stdout); open(out + '.err', 'w').write(p.stderr)
print(model, 'exit', p.returncode, round(time.time() - t, 1), 's', len(p.stdout))
