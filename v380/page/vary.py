"""vary.py FILE QUIZ: ways to weigh rare words"""
import json, os, re, subprocess, sys
S = os.environ['S']; file = sys.argv[1]
Q = [l.split(' => ') for l in open(sys.argv[2]).read().split('\n') if ' => ' in l]
src = open(S + '/big/mega/src/page.inc').read(); a = src.index('function pick(files'); body = src[a:src.index('\n}\n', a) + 3]
line = "  const rare = words.map(w => rarity(w) - (w.length > STEM ? rarity(stem(w)) : 0));"
assert line in body
ways = {'now': line, 'p1.5': line.replace('rarity(w) - (w.length > STEM ? rarity(stem(w)) : 0)', 'rarity(w) ** 1.5 - (w.length > STEM ? rarity(stem(w)) ** 1.5 : 0)'), 'p2': line.replace('rarity(w) - (w.length > STEM ? rarity(stem(w)) : 0)', 'rarity(w) ** 2 - (w.length > STEM ? rarity(stem(w)) ** 2 : 0)'),
        'bm': line.replace('rarity(w) - (w.length > STEM ? rarity(stem(w)) : 0)', 'bm(w) - (w.length > STEM ? bm(stem(w)) : 0)').replace('const rare', 'const bm = w => { const n = all.reduce((n, {p}) => n + p.count.has(w), 0); return Math.log(1 + (all.length - n + .5) / (n + .5)); }, rare')}
fun = ''.join(body.replace('function pick(', 'function pick_%d(' % i, 1).replace(line, w) for i, w in enumerate(ways.values()))
fun += body.replace('function pick(', 'function pick_t(', 1).replace('return n + rare[i] * c * 2.2 / (c + .3 + .9 * p.words / mean);', 'return n + rare[i] ** 1.5 * c * 1.6 / (c + .2 + .4 * p.words / mean);')
near = "value = all.map((x, i) => score[i] + .3 * Math.max(near(x, i - 1), near(x, i + 1)));"
assert near in body
for i, most in enumerate((3, 6)): fun += body.replace('function pick(', 'function pick_l%d(' % i, 1).replace(near, near + " const lone = words.filter(w => { const n = all.reduce((n, {p}) => n + p.count.has(w), 0); return n && n <= %d && all.length > 50 * n; }), high = Math.max(...value); lone.length && all.forEach(({p}, i) => { if (lone.some(w => p.count.has(w))) value[i] += high; });" % most)
names = list(ways) + ['sat', 'lone3', 'lone6']
JS = '''let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 100 && !kept; i++) await new Promise(f => setTimeout(f, 50));
for (let i = 0; i < 200 && !engine; i++) await new Promise(f => setTimeout(f, 50));
%s
real(kept); for (let i = 0; i < 400 && !(files.length && files.every(f => usable(f) && f.ready !== false)); i++) await new Promise(f => setTimeout(f, 50));
await new Promise(f => setTimeout(f, 1000));
const f = files[0], out = []; await index(passages(f)); const flat1 = s => s.replace(/\\s+/g, ' ');
for (const [q, key] of %s) { const row = [q]; for (const [most, how] of [[1200, {later: true}], [2000, {}]]) for (const p of [%s]) { const text = flat1(papers(p([f], q, most, how).map(p => ({...p, best: true})))); row.push(key.split(' | ').every(k => text.includes(k)) ? 1 : 0); } out.push(row); }
return JSON.stringify(out);''' % (fun, json.dumps(Q), ', '.join('pick_%d' % i for i in range(len(ways))) + ', pick_t, pick_l0, pick_l1')
r = subprocess.run(['perl', '-e', 'alarm 100; exec @ARGV', S + '/t/mega/app/ZeroDRAM.app/Contents/MacOS/ZeroDRAM', '--picture', S + '/t/mega/page/quiz.png', JS], capture_output=True, text=True, env={**os.environ, 'ZERODRAM_OPEN': file, 'ZERODRAM_CACHE': S + '/t/small/cache-page', 'ZERODRAM_FOLDER': S + '/t/pair/models'})
try: d = json.loads(r.stdout)
except Exception: sys.exit(r.stdout[:2000] + r.stderr[:2000])
print(names, '1200 again |', names, '2000 first')
for row in d:
    if len(set(row[1:])) > 1 or not row[1]: print(' '.join('+' if x else '.' for x in row[1:]), row[0])
print([sum(row[i] for row in d) for i in range(1, len(d[0]))], 'of', len(d))
