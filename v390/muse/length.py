"""length.py: how long are the vectors of the words of Muse Glimmer 1.5? The network that guesses gets them as they are, but our file only has them with equal lengths. Reads the table of the original in pieces, writes one length per word to OUT.npy"""
import os, sys, numpy as np, torch
sys.path.insert(0, os.environ.get('LARGE', '/content/zm/large')); import glimmer
s = glimmer.Source('meta-models/Muse-Glimmer-1.5-30B'); f, a, b, (V, D), kind = s.at[glimmer.WORDS]; out = np.empty(V, 'f'); n = 4096
def part(i):
    j = min(V, i + n); x = torch.from_numpy(np.frombuffer(s.read(f, a + 2 * D * i, a + 2 * D * j), 'u1').copy()).view(torch.bfloat16).view(j - i, D).float(); out[i:j] = x.square().mean(1).sqrt().numpy()
list(s.pool.map(part, range(0, V, n))); np.save(sys.argv[1], out)
q = np.quantile(out, [.01, .1, .25, .5, .75, .9, .99]); print('rms: 1% 10% 25% 50% 75% 90% 99%:', *(f'{x:.4f}' for x in q), '| in units of the median:', *(f'{x / q[3]:.2f}' for x in q))
if len(sys.argv) > 2:  # texts of glimmer_texts.py: the words as often as they occur
    x = np.load(sys.argv[2]); ids = np.concatenate([x['train'].ravel(), x['test'].ravel()]); w = out[ids]; q = np.quantile(w, [.01, .1, .25, .5, .75, .9, .99]); print('in texts:', *(f'{x:.4f}' for x in q), '| spread of the logarithm', f'{np.log(w).std():.3f}')
