"""talks.py EXACT LIGHT FOLDER: the exact file answers questions of several kinds at once, without thoughts, and the light one reads these answers"""
import json, os, sys, numpy as np, zerodram as zd
S = os.environ['S']; A, B, D = sys.argv[1:4]
Q = {'talk': ['Explain in about 150 words how a refrigerator works.', 'What should I look for when I buy a used bicycle?', 'Give me a plan for learning to run 5 km in eight weeks.'],
     'italian': ['Spiega in circa 150 parole che cosa fa il fegato.', 'Quali sono le cause principali della caduta dell\'Impero romano d\'Occidente?', 'Come si prepara un buon risotto ai funghi?'],
     'maths': ['Solve step by step: a train travels 180 km in 2 hours and then 90 km in 1.5 hours. What is its average speed?', 'Solve the equation 3x^2 - 7x + 2 = 0 step by step.', 'Compute the integral of x*exp(x) from 0 to 1 and show each step.'],
     'code': ['Write a JavaScript function that debounces another function. Only the code.', 'Write a C function that reverses a singly linked list. Only the code.', 'Write an SQL query that finds the customers without an order in the last six months. Only the code.']}
START = '<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\n\nReasoning: low\n\n# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|><|start|>user<|message|>%s<|end|><|start|>assistant<|channel|>final<|message|>'
def logs(m, h):
    z = np.concatenate([m.scores(h[i:i + 32]) for i in range(0, len(h), 32)]).astype('f4'); z -= z.max(1, keepdims=True); return z - np.log(np.exp(z.astype('f8')).sum(1, keepdims=True)).astype('f4')
keep = {}
with zd.Model(A, 0, 64, int(9e9)) as m:
    stop = set(m.encode('<|end|><|return|>', special=True))
    for kind, qs in Q.items():
        for j, q in enumerate(qs):
            p = list(m.encode(START % q, special=True)); s = m.session(len(p) + 320); h = zd.run([(s, p)])[0][-1:]; a = []; hs = [h]
            while len(a) < 230:
                t = int(m.select(h, 1)[0][0][0]) if isinstance(m.select(h, 1), tuple) else int(np.ravel(m.select(h, 1))[0])
                if t in stop: break
                a.append(t); h = zd.run([(s, [t])])[0]; hs.append(h)
            hs = np.concatenate(hs)[:len(a)]; keep[kind, j] = (p, a, logs(m, hs)); open(f'{D}/{kind}{j}.txt', 'w').write(m.decode(a))
total = {}
with zd.Model(B, 0, 64, int(9e9)) as m:
    for (kind, j), (p, a, r) in keep.items():
        ids = p + a; s = m.session(len(ids) + 64); h = np.concatenate([zd.run([(s, ids[i:i + 256])])[0] for i in range(0, len(ids), 256)])[len(p) - 1:-1]; q = logs(m, h)
        kl = (np.exp(r) * (r - q)).sum(1); same = r.argmax(1) == q.argmax(1); total.setdefault(kind, []).append((kl, same)); print(kind, j, len(a), f'kl {kl.mean():.3f} median {np.median(kl):.4f} same {same.mean():.3f}', flush=True)
for kind, v in total.items(): k, s = map(np.concatenate, zip(*v)); print(f'{kind:8} {len(k):4}: kl {k.mean():.4f}, median {np.median(k):.4f}, same best {s.mean():.4f}')
