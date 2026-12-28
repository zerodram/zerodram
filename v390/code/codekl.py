"""codekl.py EXACT LIGHT ANSWERS_PREFIX: the light file reads the answers of the exact one. Where do the chances of the next word differ?"""
import glob, os, re, sys, numpy as np, zerodram as zd
S = os.environ['S']; A, B, P = sys.argv[1:4]
src = open(S + '/t/rel381/code.py').read(); T = eval(re.search(r'^T = (\[.*?^\])', src, re.S | re.M)[1])
START = '<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\n\nReasoning: low\n\n# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|><|start|>user<|message|>%s<|end|><|start|>assistant<|channel|>final<|message|>'
out = {}
for path in A, B:
    with zd.Model(path, 0, 64, int(9e9)) as m:
        for head, what, _ in T:
            name = head.split('(')[0]; text = open(f'{P}.0.{name}.txt').read()
            p = m.encode(START % f'Write a Python function `{head}` that {what}. Only the code.', special=True); a = m.encode(text)
            ids = list(p) + list(a); s = m.session(len(ids) + 64); h = []
            for i in range(0, len(ids), 256): h.append(zd.run([(s, ids[i:i + 256])])[0])
            h = np.concatenate(h)[len(p) - 1:-1]; z = np.concatenate([m.scores(h[i:i + 32]) for i in range(0, len(h), 32)]).astype('f4')
            z -= z.max(1, keepdims=True); q = z - np.log(np.exp(z.astype('f8')).sum(1, keepdims=True)).astype('f4')
            if path == A: out[name] = (q, a)
            else:
                r, a = out.pop(name); kl = (np.exp(r) * (r - q)).sum(1); same = (r.argmax(1) == q.argmax(1)); n = np.arange(len(a))
                worst = np.argsort(-kl)[:3]
                print(f'{name:20} {len(a):4} words, kl mean {kl.mean():.3f} median {np.median(kl):.4f}, same best {same.mean():.3f}, loss {-r[n, a].mean():.3f} -> {-q[n, a].mean():.3f} |', '; '.join(f'{kl[i]:.1f} after {m.decode(list(a[max(0, i - 5):i]))!r}: {m.decode([int(a[i])])!r} not {m.decode([int(q[i].argmax())])!r}' for i in worst), flush=True)
                out['all'] = out.get('all', []) + [(kl, same)]
k, s = map(np.concatenate, zip(*out['all'])); print(f'all {len(k)}: kl {k.mean():.4f}, median {np.median(k):.4f}, same best {s.mean():.4f}')
