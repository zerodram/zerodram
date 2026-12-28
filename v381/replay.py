"""replay.py MODEL GB ROWS: real answers of the model once more, so many tokens in a pass. Milliseconds of a pass, reads of experts"""
import glob, os, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; model, gb, R = sys.argv[1], float(sys.argv[2]), [int(x) for x in sys.argv[3].split(',')]
names = sorted(glob.glob(S + '/t/again/own/t-*.i32')); rng = np.random.default_rng(1); names = [names[i] for i in rng.permutation(len(names))][:int(os.environ.get('TEXTS', 16))]
m = zd.Model(model, int(os.environ.get('T', 0)), int(os.environ.get('FLAGS', 0)), int(gb * 1e9)); zd.power(os.environ.get('POWER', 'full')); T = {r: [] for r in R}; H = []; reads = {r: [0, 0] for r in R}; end = time.time() + float(os.environ.get('SECONDS', 40))
for k, f in enumerate(names):
    ids = np.fromfile(f, 'i4').tolist(); P = np.fromfile(f.replace('/t-', '/p-'), 'i4').size; s = m.session(len(ids) + 8); s.append(ids[:P]); at = P; r = R[k % len(R)]; a = m.stats()['experts_read']; n = 0; warm = k >= len(R)
    while at + r <= len(ids) and time.time() < end:
        t = time.perf_counter(); h = zd.run([(s, ids[at:at + r])]); d = time.perf_counter() - t; at += r; n += r
        if warm and n > 6: T[r].append(d * 1e3)
        if warm and os.environ.get('SELECT'): t = time.perf_counter(); m.select(h[0], 40, False); H.append(1e3 * (time.perf_counter() - t))
    if warm: reads[r][0] += m.stats()['experts_read'] - a; reads[r][1] += n
    s.close()
for r in R:
    x = np.sort(T[r])
    if len(x): print(f'{r} rows: {len(x):5d} passes, median {np.median(x):6.2f} ms, mean {x.mean():6.2f}, best tenth {x[:max(1, len(x)//10)].mean():6.2f}; {reads[r][0] / max(1, reads[r][1]):.2f} experts read per token', flush=True)
if H: print(f'choice of a word: median {np.median(H):.2f} ms, mean {np.mean(H):.2f}')
