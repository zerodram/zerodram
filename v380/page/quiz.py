"""quiz.py FILE OLDPAGE: does the text that the page takes for a question contain the place with the answer? The old pick() against the new one"""
import json, os, re, subprocess, sys
S = os.environ['S']; file, old = sys.argv[1:3]
Q = [l.split(' => ') for l in open(sys.argv[3]).read().split('\n') if ' => ' in l]
src = open(old).read(); a = src.index('function pick(files'); body = src[a:src.index('\n}\n', a) + 3].replace('function pick(', 'function pickOld(', 1)
JS = '''let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 100 && !kept; i++) await new Promise(f => setTimeout(f, 50));
for (let i = 0; i < 200 && !engine; i++) await new Promise(f => setTimeout(f, 50));
%s
real(kept); for (let i = 0; i < 400 && !(files.length && files.every(f => usable(f) && f.ready !== false)); i++) await new Promise(f => setTimeout(f, 50));
await new Promise(f => setTimeout(f, 1000));
const f = files[0], out = []; await index(passages(f)); const flat1 = s => s.replace(/\\s+/g, ' ');
for (const [q, key] of %s) { const row = [q]; for (const [most, how] of [[1200, {later: true}], [2000, {later: true}], [2000, {}]]) for (const p of [pickOld, pick]) { const text = flat1(papers(p([f], q, most, how).map(p => ({...p, best: true})))); row.push(key.split(' | ').every(k => text.includes(k)) ? 1 : 0); } out.push(row); }
return JSON.stringify(out);''' % (body, json.dumps(Q))
r = subprocess.run(['perl', '-e', 'alarm 100; exec @ARGV', S + '/t/mega/app/ZeroDRAM.app/Contents/MacOS/ZeroDRAM', '--picture', S + '/t/mega/page/quiz.png', JS], capture_output=True, text=True, env={**os.environ, 'ZERODRAM_OPEN': file, 'ZERODRAM_CACHE': S + '/t/small/cache-page', 'ZERODRAM_FOLDER': S + '/t/pair/models'})
try: d = json.loads(r.stdout)
except Exception: sys.exit(r.stdout[:2000] + r.stderr[:2000])
print('1200 again old/new, 2000 again old/new, 2000 first old/new')
for row in d: print(' '.join('+' if x else '.' for x in row[1:]), row[0])
print([sum(row[i] for row in d) for i in range(1, 7)], 'of', len(d))
