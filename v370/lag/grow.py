"""grow.py TREE: what the page shows of every beginning of some texts"""
import json, re, subprocess, sys
sys.path.insert(0, sys.argv[1] + '/tests'); import test_page as P
script = re.search('<script>(.*)</script>', P.page(), re.S)[1]; last = script.index('// ---', script.index('function extracts('))
END = r'''
const show2 = s => blocks(s.split('\n')).map(x => show(x[1]())).join('');
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => Array.from({length: s.length + 1}, (_, i) => [growing(s.slice(0, i)), show2(growing(s.slice(0, i)))]))));'''
texts = ['La **fase luminosa** usa `ATP` e dà $E = h\\nu$ in *poco* tempo, costa 5$ o $7 e poi \\(x^2\\) fine.', '## Titolo\n\n- **uno**: a\n- due\n\n1. primo\n2. secondo', 'Ecco:\n\n| Nome | Peso |\n|---|---:|\n| **H** | 1 |\n| He | 4 |\n\nFine.', 'Codice:\n\n```python\nx = "**a**"\n```\n\nPoi $$\na = b\n$$\n\nfine [qui](https://a.it/b_c) e `*` ok', '2 * 3 * 4 = 24 e a_b_c ** 2, ~~no~~ **si**']
r = subprocess.run(['node', '-e', P.BEGIN + "const navigator = {language: 'en'};" + script[:last] + END], input=json.dumps(texts), capture_output=True, text=True)
if r.returncode: print(r.stderr[-1500:]); sys.exit(1)
out = json.loads(r.stdout)
for s, o in zip(texts, out):
    seen = None
    for i, (g, h) in enumerate(o):
        if g != seen and (len(sys.argv) > 2 or i % 3 == 0 or i == len(o) - 1): print(repr(s[max(0, i - 12):i]), '->', repr(g[-60:]), '|', h[-70:])
        seen = g
