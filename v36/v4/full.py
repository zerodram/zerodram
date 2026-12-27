"""full.py OUT MODEL TEXT|own.json PROMPT COUNT MEMORY_MB:PREFER ...  The complete V4 on this Mac: a prompt with an empty memory, then
single tokens. The experts of the first ones fill the memory: `ms` is the mean of the second half. States of prefer 0 are compared."""
import json, os, sys, time
import numpy as np
import zerodram as zd
sys.path.insert(0, os.environ['S'] + '/big/hy/bench')
from common import forget
out, path, text, prompt, count = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
def logs(m, h):
    x = np.atleast_2d(m.scores(np.atleast_2d(h))).astype('d'); x -= x.max(1, keepdims=True)
    return x - np.log(np.exp(x).sum(1, keepdims=True))
exact = None
for way in sys.argv[6:]:
    memory, prefer = (float(x) for x in way.split(':'))
    if not os.environ.get('WARM'): forget(path)
    t = time.perf_counter()
    with zd.Model(path, None, 0, int(memory * 1e6), prefer=prefer) as m:
        opened = time.perf_counter() - t
        if text.endswith('.json'): x = json.load(open(text)); prompt = x['first']; ids = np.array(x['ids'], 'i8')[:prompt + count]
        else: ids = m.encode(open(text).read())[int(os.environ.get('SKIP', 0)):][:prompt + count]
        with m.session(len(ids) + 8) as s:
            a, t = m.stats(), time.perf_counter()
            h = [np.ravel(s.append(ids[:prompt]))]
            first, b = time.perf_counter() - t, m.stats()
            rows = []
            for i in ids[prompt:]:
                c, t = m.stats(), time.perf_counter()
                h.append(np.ravel(s.append([i])))
                d = m.stats(); rows.append((1000 * (time.perf_counter() - t), d['experts_read'] - c['experts_read'], (d['moved'] - c['moved']) / 1e6))
            l = np.concatenate([logs(m, np.stack(h[i:i + 32])) for i in range(0, len(h), 32)])
            if exact is None: exact = l
            x = np.array(rows)[len(rows) // 2:]
            at = np.arange(len(l) - 1)
            kl = (np.exp(exact) * (exact - l)).sum(1)
            line = dict(text=os.path.basename(text), memory=memory, prefer=prefer, prompt=prompt, prompt_s=round(first, 2), prompt_reads=b['experts_read'] - a['experts_read'],
                        prompt_gb=round((b['moved'] - a['moved']) / 1e9, 1), ms=round(x[:, 0].mean()), median=round(float(np.median(x[:, 0]))), reads=round(x[:, 1].mean(), 1), mb=round(x[:, 2].mean()),
                        kl=round(float(kl.mean()), 5), same=round(float((l.argmax(1) == exact.argmax(1)).mean()), 3), loss=round(float(-l[at, ids[prompt:]].mean()), 4), opened=round(opened, 1), note=os.environ.get('NOTE', ''))
            print(line, flush=True); open(out, 'a').write(json.dumps(line) + '\n')
