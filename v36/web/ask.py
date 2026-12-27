"""ask.py APP MODEL OUT QUESTION...: asks in the real page with the internet on, in one conversation. OUT.json, OUT.png"""
import json, os, subprocess, sys, time
app, model, out = sys.argv[1:4]
script = '''const wait = ms => new Promise(f => setTimeout(f, ms)); await wait(700); if (engine?.settings?.model !== %s) await change({model: %s}); for (let i = 0; i < 150 && !engine?.model; i++) await wait(200);
settings.think = %s; settings.deep = false; settings.web = true; buttons(); const all = [];
for (const q of %s) {
  const t0 = Date.now(), steps = []; let first = 0, spoken = 0, said = '';
  $('text').value = q; send(); await wait(100);
  for (let i = 0; i < 1500 && live.size; i++) { const [n, me] = [...live][0]; if ((me.surfs || '') !== said) steps.push([Date.now() - t0, said = me.surfs || '']); if (n?.thoughts && !first) first = Date.now() - t0; if (n?.text && !spoken) spoken = Date.now() - t0; await wait(50); }
  await wait(300);
  const n = talk.nodes[talk.at], up = talk.nodes[n.up];
  all.push({q, steps, first, spoken, all: Date.now() - t0, words: up.found?.words, sources: up.found?.sources, thoughts: n.thoughts, text: n.text, use: n.use, problem: n.problem});
}
await wait(400); return JSON.stringify({all, page: document.body.innerText, html: log.lastElementChild?.querySelector('.text:not(details .text)')?.innerHTML?.slice(0, 3000)});''' % (json.dumps(model), json.dumps(model), os.environ.get('THINK', 'false'), json.dumps(sys.argv[4:]))
env = dict(os.environ, ZERODRAM_FOLDER=os.environ.get('FOLDER', '/private/tmp/claude-501/s/054643510231/scratchpad/t/pict/models'), ZERODRAM_CACHE='/private/tmp/claude-501/s/054643510231/scratchpad/t/web/cache')
p = subprocess.run([app + '/Contents/MacOS/ZeroDRAM', '--picture', out + '.png', script], capture_output=True, text=True, env=env)
open(out + '.json', 'w').write(p.stdout); open(out + '.err', 'w').write(p.stderr)
try: d = json.loads(p.stdout)
except ValueError: print('exit', p.returncode, p.stdout[:1500], p.stderr[-1500:]); sys.exit(1)
for r in d['all']:
    print('===', r['q']); print('  steps', r['steps'], 'first thought', r['first'], 'first word', r['spoken'], 'all', r['all'], 'tokens', (r.get('use') or {}).get('prompt_tokens'), (r.get('use') or {}).get('completion_tokens'), r.get('problem') or '')
    for i, s in enumerate(r.get('sources') or []): print(f"  [{i + 1}] {s['title'][:70]} | {s['link'][:80]} | {len(s['text'])}")
    print('  ->', r['text'][:900])
