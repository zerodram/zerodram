import sys, glob, os, collections, numpy as np
for M in sys.argv[1:]:
    kinds = collections.defaultdict(list)
    for f in glob.glob(f'/private/tmp/claude-501/s/054643510231/scratchpad/t/v4/dump/{M}/*.i16'):
        kind, mark, k, panel = os.path.basename(f)[:-4].split('_')
        kinds[(kind if kind != 'fixed' else f'fixed {int(mark) % 1000}', int(k), int(mark))].append((int(panel), f))
    seen = collections.Counter()
    print('==', M)
    for (kind, k, mark), files in sorted(kinds.items()):
        seen[kind, k] += 1
        if seen[kind, k] > 2: continue
        w = np.concatenate([np.fromfile(f, 'i2').reshape(k, 32) for _, f in sorted(files)[:64]], 1).astype('f4') # [inputs][columns]
        s = np.sqrt((w ** 2).mean(0)); most = np.abs(w).max(0); r = most / s
        row = np.sqrt((w ** 2).mean(1)); 
        steps = np.gcd.reduce(np.abs(w[:, :32]).astype(int).ravel()[:2000])
        out = np.abs(w) > 5 * s
        hot = out.any(1).mean()
        print(f'{kind:9s} {k:6d} in, {w.shape[1]:5d} out | rms of codes {np.median(s):6.1f} ({s.min():.1f}-{s.max():.1f}) | largest/rms: median {np.median(r):.1f}, 90% {np.quantile(r, .9):.1f}, worst {r.max():.1f} | beyond 5 rms {100 * out.mean():.4f}% in {100 * hot:.1f}% of the inputs | rows rms {row.min() / np.median(row):.2f}-{row.max() / np.median(row):.2f} | distinct in a column {len(np.unique(w[:, 5]))}')
