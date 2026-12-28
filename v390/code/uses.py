"""uses.py: the exact file reads code, and then talk, each under a name of its own, so the engine writes how often every expert was asked"""
import glob, os, sys, numpy as np, zerodram as zd
S = os.environ['S']; D = S + '/t/rel381/uses/'
texts = {'code': sorted(glob.glob(S + '/t/rel381/code/exact.0.*.txt')) + sorted(glob.glob(S + '/t/rel381/talks/code*.txt')), 'talk': sorted(glob.glob(S + '/t/rel381/talks/talk*.txt')) + sorted(glob.glob(S + '/t/rel381/talks/italian*.txt'))}
for k, files in texts.items():
    with zd.Model(D + k + '.zdram', 0, 64 | 32, int(9e9)) as m:
        n = 0
        for f in files:
            ids = list(m.encode(open(f).read())); s = m.session(len(ids) + 64); n += len(ids)
            for i in range(0, len(ids), 200): zd.run([(s, ids[i:i + 200])])
        print(k, len(files), 'texts', n, 'words')
