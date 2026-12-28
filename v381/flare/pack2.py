"""pack.py ROUNDED.npz OUT: a file for the engine from numbers that are rounded already (calib.py)"""
import importlib.util, os, sys, numpy as np, zerodram as zd
S = os.environ['S']; spec = importlib.util.spec_from_file_location('flare', S + '/big/quick/large/flare.py'); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
M = os.environ.get('MODEL', S + '/t/oss/gpt-oss-20b.zdram'); q = np.load(sys.argv[1]); net = T.Net(S + '/t/draft/dflare'); last = np.load(S + '/t/oss/calib.npz')['z'][1].astype('f')
z = np.load(S + '/t/flare/embed.npz'); net.empty = z['x'][list(z['ids']).index(net.mask)]; net.rounded = {k: tuple(q[f'{k}|{i}'] for i in range(4)) for k in sorted({x.split('|')[0] for x in q.files})}
m = zd.Model(M, None, 0, int(2.5e9)); assert (m.seen([net.mask])[0] == net.empty).all(); hello = m.chat([{'role': 'user', 'content': 'Hello'}])[:16]; print(hello, repr(m.decode(hello)))
T.write(sys.argv[2], M, net, last); m.flare(sys.argv[2])
with m.session(16) as s: x = s.append(hello, states=16)[1].reshape(16, 7, -1)
known = np.concatenate([np.concatenate(net.past(l, x, np.arange(16)), -1).transpose(1, 0, 2).reshape(16, -1) for l in range(8)], 1); T.write(sys.argv[2], M, net, last, hello=(hello, known)); m.flare(sys.argv[2]); T.log(os.path.getsize(sys.argv[2]))
