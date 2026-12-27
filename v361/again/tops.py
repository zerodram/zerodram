"""tops.py: reads the older texts once more with their last states, and finds the best 64 next tokens of the model for every place in all texts."""
import os, sys, glob, time, numpy as np
S = os.environ['S']; HERE = S + '/t/again/'; sys.path[:0] = [S + '/big/next/python', S + '/t/pred']; import zerodram as zd
from data import ANSWERS, CAL
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', None, 0, int(float(os.environ.get('MEMORY', '6e9')))); t0 = time.time()
for where, texts in (('test', ANSWERS), ('cal', CAL)):
    os.makedirs(HERE + where, exist_ok=True)
    for f, name in texts:
        if os.path.exists(f'{HERE}{where}/t-{name}.i32'): continue
        k = np.fromfile(f'{f}/t-{name}.i32', 'i4'); p = np.fromfile(f'{f}/p-{name}.i32', 'i4'); a = m.session(4096); X, Y = [], []
        for i in range(0, len(k), 128): (x, y), = zd.run([(a, k[i:i + 128])], states=True); X.append(x.astype('f2')); Y.append(y.astype('f2'))
        np.concatenate(Y).tofile(f'{HERE}{where}/s-{name}.f16'); np.concatenate(X).tofile(f'{HERE}{where}/x-{name}.f16'); p[:min(len(p), len(k) if len(p) < len(k) else 64)].tofile(f'{HERE}{where}/p-{name}.i32'); k.tofile(f'{HERE}{where}/t-{name}.i32'); a.close()
        print(where, name, len(k), round(time.time() - t0, 1), 's', flush=True)
n = 0
for f in sorted(glob.glob(HERE + '*/x-*.f16')):
    to = f.replace('/x-', '/best-').replace('.f16', '.npz')
    if os.path.exists(to): continue
    X = np.fromfile(f, '<f2').reshape(-1, 2048).astype('f4'); I, C = zip(*(m.select(X[i:i + 256], 64, True) for i in range(0, len(X), 256))); np.savez(to, ids=np.concatenate(I).astype('i4'), score=np.concatenate(C).astype('f4')); n += len(X)
print(n, 'places', round(time.time() - t0, 1), 's')
