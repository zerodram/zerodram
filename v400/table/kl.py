"""kl.py: what the rounding of the table costs. The same model with rows of 4.5 bits, and with so much of our rounding as rows of 1.5, 2, 2.5 and 3 bits have"""
import json, os, sys, time, numpy as np
S = os.environ['S']; W = S + '/big/windows/'; sys.path[:0] = [W + 'python', S + '/t/v2']
os.environ['ZD_TABLE'] = S + '/t/rivals/gguf/Qwen4-35B-A3B-UD-IQ2_XXS-00002-of-00002.gguf'; os.environ['ZD_MIX'] = '0'
import zerodram as zd, tasks
test = {(k, h): w for k, h, w, t in tasks.T}
rows = [json.loads(l) for l in open(S + '/t/exam/q4-gguf.jsonl')]
m = zd.Model(S + '/t/rel382/models/qwen4-35b.zdram', int(os.environ.get('THREADS', 4)), 0, float(os.environ.get('GB', 5)) * 1e9)
def talk(kind, most):
    out = []
    for x in rows:
        if x['kind'] != kind or x['round'] != 1 or (kind, x['name']) not in test: continue
        out += list(m.chat([dict(role='user', content=test[kind, x['name']])])) + list(m.encode(x['answer'])); 
        if len(out) >= most: break
        out += list(m.encode('\n\n'))
    return out[:most]
N = int(os.environ.get('N', 512))
texts = dict(python=talk('py', N), sql=talk('sql', N), js=talk('js', N))
for name, p, a in (('italian', 'README.it.md', 2500), ('english', 'docs/large.md', 9000), ('c++', 'src/host.cpp', 4000), ('commands', 'docs/terminal.md', 1500)): texts[name] = list(m.encode(open(W + p).read()[a:a + 6 * N]))[:N]
mixes = json.loads(os.environ.get('MIXES', '[0, 1, 0.71, 0.48, 0.357]')); os.environ['ZD_MIX'] = ','.join(map(str, mixes)); total = {x: [] for x in mixes}; same = {x: [] for x in mixes}; t0 = time.time()
def lp(h):
    z = np.concatenate([np.asarray(m.scores(h[i:i + 16]), np.float32) for i in range(0, len(h), 16)]); z -= z.max(1, keepdims=True); return z - np.log(np.exp(z).sum(1, keepdims=True))
for name, ids in texts.items():
    if os.environ.get('ONLY', name) != name: continue
    ses = [m.session(N + 64) for _ in mixes]; out = [[] for _ in mixes]
    for i in range(0, len(ids), 51):
        for o, h in zip(out, zd.run([(s, ids[i:i + 51]) for s in ses])): o.append(h.copy())
    at = np.arange(24, len(ids), 5); h = [np.concatenate(o)[at] for o in out]; base = lp(h[0]); line = []
    for x, y in zip(mixes[1:], h[1:]): z = lp(y); k = (np.exp(base) * (base - z)).sum(1); line.append(f'[{np.abs(y - h[0]).max():.3g}]'); total[x].append(k); same[x].append(z.argmax(1) == base.argmax(1)); line.append(f'{k.mean():.4f}')
    print(f'{name:9} {len(ids)} words, {len(at)} places, KL with 1.5 / 2 / 2.5 / 3 bits:', *line, f'{time.time() - t0:.0f} s', flush=True)
for x in mixes[1:]: k = np.concatenate(total[x]); print(f'mix {x}: KL {k.mean():.4f} median {np.median(k):.5f} same best {np.concatenate(same[x]).mean():.4f}')
