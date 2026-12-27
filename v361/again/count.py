"""How often the model wants every word, text by text, from its best 64 at every place."""
import os, glob, numpy as np
S = os.environ['S']; HERE = S + '/t/again/'; names, out = [], []
for f in sorted(glob.glob(HERE + '*/best-*.npz')):
    z = np.load(f); d, n = f.rsplit('/best-', 1); P = len(np.fromfile(f'{d}/p-{n[:-4]}.i32', 'i4')); I, c = z['ids'][P - 1:], z['score'][P - 1:] / .8
    p = np.exp(c - c.max(1, keepdims=True)); p /= p.sum(1, keepdims=True); names.append(os.path.basename(d) + '/' + n[:-4]); out.append(np.bincount(I.ravel(), p.ravel(), 248320).astype('f4'))
np.savez(HERE + 'soft.npz', names=np.array(names), soft=np.stack(out)); print(len(names), 'texts', round(float(np.sum(out))), 'places')
