"""states5.py MODEL OUT [GB]: the last states of the test texts (12 answers, 16 chats), in passes of up to 256 tokens of several texts"""
import os, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; m = zd.Model(sys.argv[1], None, 0, int(float(sys.argv[3] if len(sys.argv) > 3 else 8.2) * 1e9)); zd.power('auto'); t0 = time.time(); h = {}
f = np.load(S + '/t/oss/chats.npz'); texts = {k: f[k] for k in f.files} | {f'a-{j}': np.load(S + f'/t/draft/conv/a-{j}.npz')['ids'] for j in range(12)}
for k, t in texts.items():
    s = m.session(len(t) + 8); h[k] = np.concatenate([zd.run([(s, t[a:a + 256].astype('i8').tolist())])[0] for a in range(0, len(t), 256)]); s.close()
np.savez(sys.argv[2], **h); print(sum(map(len, texts.values())), 'tokens', f'{time.time() - t0:.0f} s')
