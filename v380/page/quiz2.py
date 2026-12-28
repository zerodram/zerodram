"""quiz2.py FILE QUIZ WORDS: does the text that the page takes for a question contain the place with the answer? With the vague words of the page, and with more of them"""
import json, os, subprocess, sys
S = os.environ['S']; file, quiz, words = sys.argv[1:4]
Q = [l.split(' => ') for l in open(quiz).read().split('\n') if ' => ' in l]
JS = '''let kept = null; const real = take; picker.onchange = () => { kept = [...picker.files]; picker.value = ''; }; picker.click();
for (let i = 0; i < 100 && !kept; i++) await new Promise(f => setTimeout(f, 50));
for (let i = 0; i < 200 && !engine; i++) await new Promise(f => setTimeout(f, 50));
real(kept); for (let i = 0; i < 400 && !(files.length && files.every(f => usable(f) && f.ready !== false)); i++) await new Promise(f => setTimeout(f, 50));
await new Promise(f => setTimeout(f, 1000));
const f = files[0], out = [], more = stems(%s); await index(passages(f)); const flat1 = s => s.replace(/\\s+/g, ' ');
const test = (q, key) => { const row = []; for (const [most, how] of [[1200, {later: true, lone: 3}], [2000, {later: true}], [2000, {}]]) { const text = flat1(papers(pick([f], q, most, how).map(p => ({...p, best: true})))); row.push(key.split('|').some(k => text.includes(flat1(k)))); } return row; };
const before = %s.map(([q, key]) => [q, test(q, key), telling(q)]); for (const w of more) VAGUE.add(w);
return JSON.stringify(before.map(([q, r, w], i) => [q, r, test(...%s[i]), w, telling(q)]));''' % (json.dumps(words), json.dumps(Q), json.dumps(Q))
r = subprocess.run(['perl', '-e', 'alarm 100; exec @ARGV', S + '/t/mega/app/ZeroDRAM.app/Contents/MacOS/ZeroDRAM', '--picture', S + '/t/mega/page/quiz.png', JS], capture_output=True, text=True, env={**os.environ, 'ZERODRAM_OPEN': file, 'ZERODRAM_CACHE': S + '/t/small/cache-page', 'ZERODRAM_FOLDER': S + '/t/pair/models'})
try: d = json.loads(r.stdout)
except Exception: sys.exit(r.stdout[:2000] + r.stderr[:2000])
print('found, with the words of now / with more:', [sum(x[1][i] for x in d) for i in range(3)], [sum(x[2][i] for x in d) for i in range(3)], 'of', len(d))
for x in d:
    if x[1] != x[2]: print('  ', x[1], x[2], x[0], sorted(set(x[3]) - set(x[4])))
print('   questions with fewer words now:', sum(x[3] != x[4] for x in d), sorted({w for x in d for w in set(x[3]) - set(x[4])}))
