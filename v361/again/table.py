"""table.py FOLDER ROWS OWN POWER PRIOR: the small table, chosen without the texts of the test"""
import sys, time; args = sys.argv[1:]; sys.argv = ['x']; start = time.time(); exec(open('choose3.py').read().split("if __name__")[0])
import os; sys.path[:0] = [S + '/big/next/python']; import zerodram as zd
use = [not n.startswith('test/') for n in names]; ids, s = pick(int(args[1]), float(args[2]), use, b=float(args[4]), wide=float(args[3])); ids = np.sort(ids); has = np.zeros(V, bool); has[ids] = 1
old = np.zeros(V, bool); old[np.load(P + 'ids.npy')] = 1; print('new words', int((has & ~old).sum()), 'in the test before and now', {n[5:]: (round(float(x[old].sum() / x.sum()), 3), round(float(x[has].sum() / x.sum()), 3)) for n, x in zip(names, soft) if n.startswith('test/')})
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 8, 1, int(3e9)); out = np.empty((len(ids), 2048), 'f4')
for a in range(0, 2048, 64): x = np.zeros((64, 2048), 'f4'); x[np.arange(64), a + np.arange(64)] = 1; out[:, a:a + 64] = np.asarray(m.scores(x))[:, ids].T
# how often: the mixture without the power, for the rounding of the rows
_, q = pick(int(args[1]), float(args[2]), use, b=float(args[4]), wide=1.); np.save(args[0] + '/ids.npy', ids.astype('i4')); np.save(args[0] + '/head.npy', out); np.save(args[0] + '/often.npy', (q / q[:248044].sum())[ids].astype('f4')); print('finite', np.isfinite(out).all(), round(time.time() - start, 1), 's')
