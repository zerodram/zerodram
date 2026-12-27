import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/big/next/python', S + '/t/pred']
import student; from student import *; from data import *
import zerodram as zd
name = sys.argv[1]; m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', memory=int(4e9)); s = m.scout(name + '.zdram')
net = Net(Files(S + '/t/mtp/mtp.bin'), np.load(S + '/t/mtpq/order.npy')); st = Student(name + '.pickle', net)
H, V, k, P = text(*ANSWERS[1]); n = 376; H, V = H[:n], V[:n]
a = s.session(4096); x = np.concatenate([zd.run([(a, k[1 + i:1 + min(n, i + 200)])], [H[i:i + 200].reshape(-1, 8192)])[0] for i in range(0, n, 200)])
y = st(H, V); keep = student.codes; student.codes = lambda x: x; z = st(H, V); student.codes = keep
d = lambda a, b: np.sqrt(((a - b)**2).sum(1) / (z**2).sum(1))
for t, v in (('engine - numpy', d(x, y)), ('engine - exact inputs', d(x, z)), ('numpy - exact inputs', d(y, z))): print(f'{t:24}', 'mean', v.mean().round(4), 'first', v[:5].round(3), 'worst rows', np.argsort(-v)[:6], np.sort(-v)[:6].round(3) * -1)
