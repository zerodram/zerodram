"""replay_oss.py GB ROWS: the answers of gen.py once more, so many tokens in a pass. Milliseconds of a pass, reads of experts, choice of the words together"""
import glob, os, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; gb, R = float(sys.argv[1]), [int(x) for x in sys.argv[2].split(',')]; names = [S + f'/t/draft/conv/a-{k}.npz' for k in (0, 6, 1, 7, 3, 8, 5, 9, 2, 10, 4)]
m = zd.Model(S + '/t/oss/gpt-oss-20b.zdram', int(os.environ.get('T', 0)), int(os.environ.get('FLAGS', 0)), int(gb * 1e9)); zd.power(os.environ.get('POWER', 'full')); T = {r: [] for r in R}; H = {r: [] for r in R}; reads = {r: [0, 0] for r in R}; end = time.time() + float(os.environ.get('SECONDS', 40)); skip = int(os.environ.get('WARM', 2))
for k, f in enumerate(names):
    z = np.load(f); ids = z['ids'].tolist(); P = int(z['prompt']); s = m.session(len(ids) + 8); s.append(ids[:P]); at = P; warm = k >= skip; a = m.stats()['experts_read']; i = 0; b = {r: 0 for r in R}
    while at + max(R) <= len(ids) and time.time() < end:
        r = R[(i // 8) % len(R)]; i += 1; a = m.stats()['experts_read']; t = time.perf_counter(); h = zd.run([(s, ids[at:at + r])]); d = time.perf_counter() - t; at += r; c = m.stats()['experts_read']
        if warm: T[r].append(d * 1e3); reads[r][0] += c - a; reads[r][1] += r
        t = time.perf_counter(); m.select(h[0], 40, False)
        if warm: H[r].append(1e3 * (time.perf_counter() - t))
    s.close()
for r in R:
    x = np.sort(T[r])
    if len(x): print(f'{gb} GB, {r} rows: {len(x):4d} passes, median {np.median(x):6.2f} ms, mean {x.mean():6.2f}, best tenth {x[:max(1, len(x)//10)].mean():6.2f}; {reads[r][0] / max(1, reads[r][1]):.2f} experts read per token; choice of one state {np.median(H[r]):.2f} ms', flush=True)
