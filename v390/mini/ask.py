"""ask.py PORT OUT [ROUNDS] [think]: how good is a model behind an OpenAI-like server (llama.cpp on a borrowed machine)? Eight questions in Italian, whose answers are printed, and 40 small programs that are run.
Only for a machine that is thrown away afterwards: the programs of the model run there without a fence, five seconds each"""
import http.client, json, os, re, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + '/../repair'); import tasks
P, OUT = int(sys.argv[1]), sys.argv[2]; ROUNDS = int(sys.argv[3]) if len(sys.argv) > 3 else 1; THINK = 'think' in sys.argv
IT = ['Spiega in sei righe la differenza tra mitosi e meiosi.', 'Scrivi una breve mail formale per chiedere un colloquio a un professore universitario.', 'Un treno parte alle 9:40 e arriva alle 13:05. Quanto dura il viaggio? Rispondi con una frase.',
      'Riassumi in tre punti perché il cielo è blu.', 'Correggi gli errori: "Se io avrei avuto tempo, venivo a la festa e gli avrei portato un regalo a lei."', 'Chi ha scritto I promessi sposi, e di che cosa parla? Quattro righe.',
      'Dammi una ricetta semplice per le lasagne, con dosi per quattro persone.', 'Che cosa significa il proverbio "chi va piano va sano e va lontano"? Fai un esempio dalla vita di tutti i giorni.']
def ask(text, most, seed):
    c = http.client.HTTPConnection('127.0.0.1', P, timeout=1800); body = dict(messages=[dict(role='user', content=text)], max_tokens=most, temperature=.6, top_p=.95, seed=seed, chat_template_kwargs=dict(enable_thinking=THINK), reasoning_effort='medium' if THINK else 'none')
    c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r['choices'][0]['message'].get('content') or '', r['usage']['completion_tokens']
def code(a, lang): m = re.findall(r'```[a-zA-Z]*\n(.*?)```', a, re.S); return max(m, key=len) if m else a
def runs(kind, name, test, a):
    if kind == 'sql':
        import sqlite3; d = sqlite3.connect(':memory:'); d.executescript(tasks.SCHEMA + tasks.ROWS)
        try: got = [tuple(r) for r in d.execute(code(a, 'sql').strip().rstrip(';'))]
        except Exception as e: return False, str(e)
        return got == test, str(got)[:150]
    f = name.split('(')[0]
    with tempfile.TemporaryDirectory() as t:
        if kind == 'py': p, cmd = 'x.py', ['python3', '-I', 'x.py']; s = code(a, 'python') + f'\nf={f}\nassert ({test})\nprint("GOOD")\n'
        else: p, cmd = 'x.js', ['node', 'x.js']; s = code(a, 'javascript') + f'\n;{{const f={f}; if(!({test})) throw 1; console.log("GOOD")}}\n'
        open(f'{t}/{p}', 'w').write(s)
        try: r = subprocess.run(cmd, cwd=t, capture_output=True, text=True, timeout=5)
        except subprocess.TimeoutExpired: return False, 'too slow'
        return 'GOOD' in r.stdout, (r.stderr.strip().splitlines() or [''])[-1][:150]
SHORT = 'SHORT' in os.environ; FIRST = int(os.environ.get('FIRST', 0)); IT = IT[:3] if SHORT else IT[3:] if FIRST else IT  # SHORT: for a machine that writes a word per second. FIRST: goes on with this round
begin, words, good = time.time(), 0, {}
for i, q in enumerate(IT): a, n = ask(q, 160 if SHORT else 400 if not THINK else 4000, i); words += n; print(f'\n### {q}\n{a}', flush=True)
old = eval(re.search(r'^T = (\[.*?^\])', open(HERE + '/../repair/code.py').read(), re.S | re.M)[1]); jobs = [('py', h, f'Write a Python function `{h}` that {w}. Only the code.', t) for h, w, t in old] + tasks.T
for k in range(FIRST, ROUNDS):
    for i, (kind, name, text, test) in enumerate(jobs):
        a, n = ask(text, 700 if not THINK else 6000, 1000 * k + i); words += n; ok, why = runs(kind, name, test, a); good.setdefault(kind, []).append(ok); open(OUT, 'a').write(json.dumps(dict(round=k, kind=kind, name=name, ok=ok, why=why, tokens=n, answer=a)) + '\n')
        print('ok   ' if ok else 'WRONG', name, '' if ok else why, flush=True)
print({k: f'{sum(v)} of {len(v)}' for k, v in good.items()}, words, 'words', f'{words / (time.time() - begin):.1f} per second')
