"""answer.py make | way neural|processor | original | compare: an answer of gpt-oss about a document, against OpenAI's original."""
import os, sys, time, warnings, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'; K = S + '/t/oss/answer'; P = os.path.expanduser('~/Library/Application Support/ZeroDRAM/models/gpt-oss-20b.zdram')
sys.path.insert(0, S + '/big/oss/large'); warnings.filterwarnings('ignore'); import zerodram as zd
what = sys.argv[1]; Q = ('What does this program do, which computers does it run on, and what are its limits? Answer in about 200 words, then list three things that a new user should try first.',
                         'Scrivi in italiano un riassunto di circa 150 parole di questo documento e poi elenca i tre limiti più importanti.')
def model(neural): return zd.Model(P, 0, 16 | (64 if neural else 0), 8_590_000_000)
zd.power('auto')
if what == 'make':
    with model(True) as m:
        doc = m.decode(m.encode(open(S + '/t/read/public.en.txt').read())[:2300]); out = {}
        for k, q in enumerate(Q):
            ids = [int(x) for x in m.chat([{'role': 'user', 'content': 'README.md:\n\n' + doc + '\n\n' + q}])]; n = len(ids)
            with m.session(n + 700) as s:
                h = s.append(ids); done = 0
                for _ in range(600):
                    t = int(m.select(h, 1)[0]); ids.append(t); piece = m.decode([t]); done = done or 0
                    if t in (200002, 200012): break
                    h = s.append([t])
            out[f'ids{k}'], out[f'n{k}'] = np.array(ids), n; print(k, n, len(ids) - n, repr(m.decode(ids[n:]))[:1500], flush=True)
        np.savez(K + '.npz', **out)
z = np.load(K + '.npz'); T = [(z[f'ids{k}'], int(z[f'n{k}'])) for k in range(len(Q))]
if what == 'way':
    with model(sys.argv[2] == 'neural') as m:
        for k, (ids, n) in enumerate(T):
            with m.session(len(ids) + 8) as s:
                t = time.time(); h = [s.append([int(x) for x in ids[:n]])]; t = time.time() - t; h += [s.append([int(x)]) for x in ids[n:-1]]
            np.save(f'{K}-{sys.argv[2]}{k}.npy', np.array(h)); print(sys.argv[2], k, 'read in %.1f s' % t, 'helped', m.stats()['neural'], flush=True)
if what == 'original':
    import gptoss as G
    o = G.Original(G.Weights(S + '/t/hf/oss'))
    for k, (ids, n) in enumerate(T): t = time.time(); np.save(f'{K}-original{k}.npy', o.run([ids])[0][n - 1:-1]); print('original', k, '%.0f s' % (time.time() - t), flush=True)
if what == 'compare':
    import gptoss as G
    soft = lambda s: (lambda q: q - np.log(np.exp(q).sum(1, keepdims=True)))(s.astype('d') - s.max(1, keepdims=True)); o = G.Original(G.Weights(S + '/t/hf/oss')); tot = {}
    with zd.Model(P, 4, 0, 1) as m:
        for k, (ids, n) in enumerate(T):
            want = np.load(f'{K}-original{k}.npy'); nxt = ids[n:]; r = np.arange(len(want)); p = np.concatenate([soft(o.scores(want[a:a + 32])) for a in range(0, len(want), 32)])
            for w in 'neural', 'processor':
                h = np.load(f'{K}-{w}{k}.npy'); q = np.concatenate([soft(m.scores(np.ascontiguousarray(h[a:a + 32]))) for a in range(0, len(h), 32)]); kl = (np.exp(p) * (p - q)).sum(1)
                tot.setdefault(w, []).append(np.stack([kl, p.argmax(1) == q.argmax(1), -p[r, nxt], -q[r, nxt]])); x = tot[w][-1]
                print(k, w, '%d tokens: KL mean %.4f median %.4f 90%% %.4f; same best %.3f; loss original %.4f, ours %.4f' % (len(want), kl.mean(), np.median(kl), np.quantile(kl, .9), x[1].mean(), x[2].mean(), x[3].mean()), flush=True)
    for w, v in tot.items(): x = np.concatenate(v, 1); print('both', w, '%d tokens: KL %.4f, median %.4f, same best %.3f' % (x.shape[1], x[0].mean(), np.median(x[0]), x[1].mean()))
