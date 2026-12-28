"""mem.py ROWS GB: real answers of Qwen4 once more with so much memory; milliseconds of a pass, experts read"""
import glob, os, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; R = int(sys.argv[1]); GB = float(sys.argv[2]); names = sorted(glob.glob(S + '/t/again/own/t-*.i32')); rng = np.random.default_rng(1); names = [names[i] for i in rng.permutation(len(names))]
m = zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 0, 64, int(GB * 1e9)); zd.power('full'); T = []; reads = []; end = time.time() + float(os.environ.get('SECONDS', 40)); total = 0; skip = int(os.environ.get('SKIP', 300)); used = []
for k, f in enumerate(names):
    if time.time() > end: break
    ids = np.fromfile(f, 'i4').tolist(); P = np.fromfile(f.replace('/t-', '/p-'), 'i4').size; s = m.session(len(ids) + 8); s.append(ids[:P]); at = P; i = 0
    while at + R <= len(ids) and time.time() < end:
        a = m.stats()['experts_read']; t = time.perf_counter(); zd.run([(s, ids[at:at + R])]); d = time.perf_counter() - t; at += R; i += 1; total += 1
        if total > skip and i > 2: T.append(d * 1e3); reads.append(m.stats()['experts_read'] - a)
    s.close()
T = np.array(T); q = m.stats(); print(f'{GB} GB, {R} rows: {len(T)} passes, mean {T.mean():6.2f} ms (± {T.std() / len(T)**.5:.2f}), median {np.median(T):6.2f}, {np.mean(reads):5.2f} experts read per pass, {q.get("weights_held", 0) / 1e9:.2f} GB held', flush=True)
