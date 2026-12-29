"""uses2.py EXACT ANSWERS.jsonl: the exact file reads the answers, every kind under a name of its own, so the engine writes how often every expert was asked"""
import os, sys, numpy as np, zerodram as zd
S = os.environ['S']; sys.path.insert(0, S + '/t/v2'); from text import lines, tokens
A, F = sys.argv[1:3]; D = S + '/t/v2/uses/'; os.makedirs(D, exist_ok=True); R = lines(F); zd.power('auto')
for k in dict.fromkeys(r['kind'] for r in R):
    if not os.path.islink(D + k + '.zdram'): os.symlink(os.path.realpath(A), D + k + '.zdram')
    if os.path.exists(D + k + '.zdram.uses'): os.remove(D + k + '.zdram.uses')
    with zd.Model(D + k + '.zdram', 0, 64 | 32, int(8.4e9)) as m:
        n = 0
        for r in R:
            if r['kind'] != k: continue
            ids, _ = tokens(m, r); s = m.session(len(ids) + 64); n += len(ids)
            for i in range(0, len(ids), 200): zd.run([(s, ids[i:i + 200])])
        print(k, sum(r['kind'] == k for r in R), 'texts', n, 'words', flush=True)
