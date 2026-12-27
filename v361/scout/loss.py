import os, sys, numpy as np
S = os.environ['S']; sys.argv = ['x']; exec(open('choose.py').read().split("for n in (32768")[0])
sys.path[:0] = [S + '/t/mtpq']
g = {n: np.load(f'{S}/t/mtpq/g2-{n}.npz') for n in ('foto', 'code', 'tabella', 'story', 'riassunto')}
for n in (24576, 32768, 49152, 65536, 98304, V):
    a = np.zeros(V, bool); a[pick(n, w_p=.6)[0]] = 1; line = []
    for k, d in g.items():
        ids, s, want, r = d['ids'], d['s'].copy(), d['want'], d['r']; s[~a[ids]] = -1e9; best = ids[np.arange(len(ids)), s.argmax(1)]; line.append(np.mean((best == want)[r]))
        # with the words that the text has so far
        P = int(d['P']); t = np.fromfile(f'{S}/t/mtpq/t-{k}.i32', 'i4'); s2 = d['s'].copy()
        for i in range(len(ids)): s2[i][~(a[ids[i]] | np.isin(ids[i], t[:i + 2]))] = -1e9
        best = ids[np.arange(len(ids)), s2.argmax(1)]; line.append(np.mean((best == want)[r]))
    print(n, 'right', np.round(line[::2], 3), 'mean', round(np.mean(line[::2]), 3), '| with the words of the text too', np.round(line[1::2], 3), 'mean', round(np.mean(line[1::2]), 3))
