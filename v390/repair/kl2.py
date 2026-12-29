"""kl2.py keep EXACT ANSWERS.jsonl KEEP.npz | kl2.py read LIGHT KEEP.npz [NAME]: how far the chances of the next word are from those of the exact file where the model has written, by kind of text.
What is kept of the exact file: the 256 likeliest words of every place with the logarithms of their chances, and the sum of the others"""
import os, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; sys.path.insert(0, S + '/t/v2'); from text import lines, tokens
def logs(m, h):
    z = m.scores(h).astype('f4'); z -= z.max(1, keepdims=True); return z - np.log(np.exp(z.astype('f8')).sum(1, keepdims=True)).astype('f4')
def states(m, ids): s = m.session(len(ids) + 64); return np.concatenate([zd.run([(s, ids[i:i + 256])])[0] for i in range(0, len(ids), 256)])
ONLY = os.environ.get('ONLY', '').split(); EVERY = int(os.environ.get('EVERY', 3)); begin = time.time(); zd.power(os.environ.get('POWER', 'cool'))
if sys.argv[1] == 'keep':
    A, F, K = sys.argv[2:5]; ids, at, first, kind, best, log, rest = [], [], [0], [], [], [], []
    with zd.Model(A, 0, 64, int(8.4e9)) as m:
        for r in lines(F):
            x, own = tokens(m, r); h = states(m, x)[own]; ids += x; at.append(np.array(own) + first[-1]); first.append(len(ids)); kind.append(r['kind'])
            for i in range(0, len(h), 32): q = logs(m, h[i:i + 32]); b = np.argpartition(-q, 256, 1)[:, :256]; v = np.take_along_axis(q, b, 1); o = np.argsort(-v, 1); b, v = (np.take_along_axis(y, o, 1) for y in (b, v)); best.append(b.astype('i4')); log.append(v); rest.append(1 - np.exp(v.astype('f8')).sum(1))
    np.savez(K, ids=np.array(ids, 'i4'), at=np.concatenate(at), first=first, kind=kind, best=np.concatenate(best), log=np.concatenate(log), rest=np.concatenate(rest)); print(len(ids), 'words,', sum(map(len, at)), 'written by the model', f'{time.time() - begin:.0f} s')
else:
    B, K = sys.argv[2:4]; d = dict(np.load(K)); kl, same, loss, where = [], [], [], []; n = 0
    with zd.Model(B, 0, 64, int(8.4e9)) as m:
        for t, (a, b) in enumerate(zip(d['first'], d['first'][1:])):
            if ONLY and d['kind'][t] not in ONLY: continue
            k0 = np.nonzero((d['at'] >= a) & (d['at'] < b))[0][::EVERY]; own = d['at'][k0]; h = states(m, [int(x) for x in d['ids'][a:b]])[own - a]
            for i in range(0, len(h), 32):
                q = logs(m, h[i:i + 32]); k = k0[i:i + 32]; p = d['log'][k]; w = np.take_along_axis(q, d['best'][k], 1); rest = np.clip(d['rest'][k], 1e-9, 1); other = np.clip(1 - np.exp(w.astype('f8')).sum(1), 1e-9, 1)
                kl.append((np.exp(p) * (p - w)).sum(1) + rest * np.log(rest / other)); same.append(q.argmax(1) == d['best'][k][:, 0]); nxt = d['ids'][own[i:i + 32] + 1]; loss.append(-q[np.arange(len(q)), nxt]); n += len(q)
            where += [d['kind'][t]] * len(own)
    kl, same, loss, where = map(np.concatenate, (kl, same, loss, [where])); name = sys.argv[4] if len(sys.argv) > 4 else os.path.basename(B)
    np.savez(S + f'/t/v2/kl-{name}.npz', kl=kl, same=same, loss=loss, kind=where)
    print(name, '|', ' | '.join(f'{k} {kl[where == k].mean():.4f} {100 * same[where == k].mean():.1f}%' for k in dict.fromkeys(where)), f'| all {kl.mean():.4f} {100 * same.mean():.1f}% ({len(kl)} words, {time.time() - begin:.0f} s)')
