"""pace.py MODEL GB ROWS: ms of a pass over real answers, the numbers of rows take turns every 8 passes in the same text; the first two seconds do not count"""
import glob, os, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; model, gb, R = sys.argv[1], float(sys.argv[2]), [int(x) for x in sys.argv[3].split(',')]
names = sorted(glob.glob(S + '/t/again/own/t-*.i32')); rng = np.random.default_rng(int(os.environ.get('SEED', 1))); names = [names[i] for i in rng.permutation(len(names))]
m = zd.Model(model, 0, int(os.environ.get('FLAGS', 64)), int(gb * 1e9)); zd.power(os.environ.get('POWER', 'full')); T = {r: [] for r in R}; reads = {r: 0 for r in R}; count = 0; begin = None; span = float(os.environ.get('SECONDS', 20))
for f in names:
    ids = np.fromfile(f, 'i4').tolist(); P = np.fromfile(f.replace('/t-', '/p-'), 'i4').size; s = m.session(len(ids) + 8); s.append(ids[:P]); at = P; begin = begin or time.time(); n = 0
    while at + 8 <= min(len(ids), P + 320) and time.time() < begin + span:
        r = R[count // 8 % len(R)]; a = m.stats()['experts_read']; t = time.perf_counter(); zd.run([(s, ids[at:at + r])]); d = time.perf_counter() - t; at += r; count += 1; n += 1
        if time.time() > begin + 2 and n > 6: T[r].append(d * 1e3); reads[r] += m.stats()['experts_read'] - a
    s.close()
    if time.time() > begin + span: break
print('; '.join(f'{r} rows {np.median(T[r]):6.2f} ms, mean {np.mean(T[r]):6.2f}, best tenth {np.sort(T[r])[:max(1, len(T[r]) // 10)].mean():5.2f} ({len(T[r])}, {reads[r] / len(T[r]):.1f} read)' for r in R))
