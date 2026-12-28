"""trace.py OUT: which experts gpt-oss asks for every token of its real answers: [tokens][24][4], and where the texts begin"""
import glob, os, sys, numpy as np, zerodram as zd
S = os.environ['S']; m = zd.Model(S + '/t/oss/gpt-oss-20b.zdram', 0, 0, int(8.59e9)); N = 0; begin = []; prompts = []; ids_all = []
for f in sorted(glob.glob(S + '/t/flare/states/*.npz')):
    ids = np.load(f)['ids'].tolist(); s = m.session(len(ids) + 8); begin.append(N); ids_all += ids; N += len(ids); open(os.environ['TRACE4'] + '.n', 'a').write(f'{len(ids)}\n')
    for i in range(0, len(ids), 200): zd.run([(s, ids[i:i + 200])])
    s.close()
v = np.fromfile(os.environ['TRACE4'], 'i4'); out = np.full((N, 24, 4), -1, 'i2'); at = 0; pos = [0] * 24
while at < len(v): l, n, K, E = v[at:at + 4]; p = v[at + 4:at + 4 + n * K].reshape(n, K); out[pos[l]:pos[l] + n, l] = p[:, :4]; pos[l] += n; at += 4 + n * K
print(pos[:3], N, K, E); np.savez(sys.argv[1], experts=out, begin=begin, ids=ids_all)
