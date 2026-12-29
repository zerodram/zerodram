import sys, numpy as np, zerodram as zd
d = np.load('keep.npz'); ids = [int(x) for x in d['ids'][:int(sys.argv[4])]]
with zd.Model(sys.argv[1], 0, int(sys.argv[2]), int(float(sys.argv[3]))) as m:
    s = m.session(len(ids) + 64)
    for i in range(0, len(ids), 256):
        try: h = zd.run([(s, ids[i:i + 256])])[0]; print(i, 'ok', h[-1][:3])
        except Exception as e: print(i, 'failed:', e); break
