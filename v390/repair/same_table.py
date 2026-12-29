import os, numpy as np, zerodram as zd
S = os.environ['S']; H = np.load(S + '/t/draft/sieve/oss.states.npy', mmap_mode='r'); h = np.array(H[1000:1016]).astype('f4'); r = []
for f in (S + '/t/oss/gpt-oss-20b.zdram', S + '/t/v2/final/gpt-oss-20b-fast.zdram'):
    m = zd.Model(f, 0, 0, int(2.5e9)); r.append(m.scores(h)); m.close() if hasattr(m, 'close') else None; del m
print('largest difference of the scores', np.abs(r[0] - r[1]).max(), 'their spread', r[0].std())
