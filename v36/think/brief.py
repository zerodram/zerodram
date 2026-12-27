"""brief.py MODEL OUT: does the model think shorter if its thoughts begin with a sentence that says so? Same questions, temperature 0, at most 1000 tokens
of thoughts, then the line that ends them."""
import json, os, re, sys, time
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'think.py')).read()
exec(src[src.index('Q = ['):src.index('M, OUT')], globals())
import zerodram as zd
M, OUT = sys.argv[1:3]
WAYS = {'once': ('', 'I will work through this step by step, write every step only once, check the result once, and then answer.\n'),
        'plain': ('', ''),
        'seed': ('', 'The user wants a quick answer. I will take only the steps that matter, one short line each, and check the result once.\n')}
zd.power('auto')
done = {(r['q'], r['way']) for r in map(json.loads, open(OUT))} if os.path.exists(OUT) else set()
pick = [Q[i] for i in (0, 2, 3, 7, 9, 10, 14, 16, 18, 5, 11, 22, 1, 4)]
with zd.Model(M, None, 32, int(float(os.environ.get('GB', '8.59')) * 1e9)) as m:
    one = lambda t: int(m.encode(t, True)[0]); end = one('</think>'); stop = {one('<|im_end|>'), one('<|endoftext|>')}
    enc = lambda t, special=False: [int(i) for i in m.encode(t, special)]
    hint = enc('Considering the limited time by the user, I have to give the solution based on the thinking directly now.\n') + enc('</think>\n\n', True)
    for q, right, way, (system, seed) in [(q, r, w, WAYS[w]) for few in (pick[:7], pick[7:]) for w in ('seed', 'once', 'plain') for q, r in few]:
        for _ in range(1):
            if (q, way) in done: continue
            talk = ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': q}]
            text = m.decode([int(i) for i in m.chat(talk)]); text = text[:text.rindex('assistant\n') + 10] + '<think>\n'
            s = m.session(3000); t0 = time.time(); h = s.append(enc(text, True) + enc(seed)); out = []; cut = False
            while True:
                t = int(m.select(h, 1)[0][0, 0])
                if t == end: h = s.append(enc('</think>\n\n', True)); break
                out.append(t); h = s.append([t])
                if len(out) >= 1000: cut = True; h = s.append(hint); break
            t1 = time.time(); ans = []
            for _ in range(500):
                t = int(m.select(h, 1)[0][0, 0])
                if t in stop: break
                ans.append(t); h = s.append([t])
            s.close(); a = m.decode(ans); good = bool(re.search(right, a[-700:] if len(a) > 700 and 'Python' not in q else a, re.I))
            open(OUT, 'a').write(json.dumps(dict(q=q, way=way, thoughts=len(out), cut=cut, good=good, seconds=round(time.time() - t0, 1), answer=a, words=m.decode(out)), ensure_ascii=False) + '\n')
            print(f"{q[:40]!r:44} {way:7} {len(out):5}{'…' if cut else ' '} {'ok' if good else 'NO'} answer {len(ans):4} {time.time() - t0:6.1f} s", flush=True)
