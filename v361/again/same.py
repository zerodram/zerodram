"""The scout in the engine against numpy, and how often it is right."""
import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/big/next/python', S + '/t/pred']
from student import *; from data import *
import zerodram as zd
name = sys.argv[1]; m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', memory=int(4e9)); s = m.scout(name + '.zdram')
net = Net(Files(S + '/t/mtp/mtp.bin'), np.load(S + '/t/mtpq/order.npy')); st = Student(name + '.pickle', net)
for folder, t in ANSWERS[:int(sys.argv[2])]:
    H, V, k, P = text(folder, t); n = min(len(H), 512); H, V = H[:n], V[:n]
    a = s.session(4096); out = []; t0 = time.time()
    for i in range(0, n, 200): out += [z[0] for z in zd.run([(a, k[1 + i:1 + min(n, i + 200)])], [H[i:i + 200].reshape(-1, 8192)])]
    x = np.concatenate(out); t1 = time.time() - t0
    y = st(H, V)
    e = np.sqrt(((x - y)**2).sum(1) / (y**2).sum(1)); g, _ = s.select(x[:256], 1); ids = st.m['ids']; q = st.m['table']
    b = s.session(4096); one = np.concatenate([zd.run([(b, k[1 + i:2 + i])], [H[i:i + 1].reshape(1, 8192)])[0][0] for i in range(60)])
    want = k[2:2 + min(n, 256)]; g = g[:len(want), 0]
    print(t, n, 'difference', e.mean().round(4), e.max().round(4), 'first rows', e[:4].round(4), 'one at a time', np.array_equal(one, x[:60]), 'right', np.mean((g == want)[max(0, P - 1):]).round(3), 'ms', round(t1 * 1e3, 1), flush=True)
