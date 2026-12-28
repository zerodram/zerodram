"""real.py TREE FILE...: every beginning of real answers: does something go away again, how long does nothing change, what is raw?"""
import json, re, subprocess, sys, time
sys.path.insert(0, sys.argv[1] + '/tests'); import test_page as P
script = re.search('<script>(.*)</script>', P.page(), re.S)[1]; last = script.index('// ---', script.index('function extracts('))
END = r'''
const text = s => blocks(s.split('\n')).map(([, make]) => make().textContent).join('\n');
const raw = s => { const t = blocks(s.split('\n')); let n = 0; const walk = e => { if (e.tagName === 'CODE' || e.tagName === 'code' || e.tagName === 'PRE') { return; } for (const c of e.childNodes || []) if (typeof c === 'string' || c.nodeType === 3 || c.data !== undefined) { const v = typeof c === 'string' ? c : c.data ?? c.textContent; if (/\*\*|\\[a-z]{2,}|\$\$|\x03/.test(v || '')) n++; } else walk(c); }; t.forEach(([, make]) => walk(make())); return n; };
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => { const all = [], bad = []; let before = '', still = 0, worst = 0, where = 0, back = 0, first = null, crude = 0, crudeAt = null;
  const full = raw(s);
  for (let i = 0; i <= s.length; i++) { const g = growing(s.slice(0, i)), t = text(g); if (t === before) { if (++still > worst) worst = still, where = i; } else still = 0;
    let k = 0; const n = Math.min(t.length, before.length); while (k < n && t[k] === before[k]) k++; const lost = before.replace(/\s+$/, '').length - k; if (lost > 0) { back++; if (lost > 3) first ??= [i, lost, before.slice(-40), t.slice(-40)]; }
    const r = raw(g); if (r > full) { crude++; crudeAt ??= [i, g.slice(-60)]; } before = t; }
  return {letters: s.length, worst, at: s.slice(Math.max(0, where - worst), where), back, first, crude, crudeAt, whole: text(growing(s)) === text(s)}; })));'''
texts = json.load(open(sys.argv[2]))
r = subprocess.run(['node', '-e', P.BEGIN + "const navigator = {language: 'en'};" + script[:last] + END], input=json.dumps(texts), capture_output=True, text=True)
if r.returncode: print(r.stderr[-1500:]); sys.exit(1)
for i, o in enumerate(json.loads(r.stdout)): print(i, o['letters'], 'still', o['worst'], repr(o['at'][:70]), '| goes back', o['back'], o['first'], '| raw', o['crude'], o['crudeAt'], '' if o['whole'] else 'END DIFFERS')
