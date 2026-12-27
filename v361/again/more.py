"""more.py: reads other texts: the rest of the sample texts, and the documents of this project."""
import os, sys, glob, time, numpy as np
S = os.environ['S']; HERE = S + '/t/again/'; sys.path[:0] = [S + '/big/next/python']; import zerodram as zd
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', None, 0, int(8.59e9)); zd.power(os.environ.get('POWER', 'auto')); t0 = time.time(); z = np.load(S + '/t/dna/texts.npz'); os.makedirs(HERE + 'more', exist_ok=True)
used = ('it1', 'it2', 'it3', 'en1', 'en3', 'es', 'fr', 'de', 'zh1', 'py1', 'cpp', 'pt'); jobs = []
for k in z.files:
    x = np.asarray(z[k]).ravel().astype('i4')
    if k in used: jobs.append((k + '-b', x[1024 - 64:]))
    elif k[:2] in ('en', 'py'): jobs.append((k, x))
    else: jobs.append((k, x[:832]))
for f, most in (('README.it.md', 9), ('README.md', 5), ('docs/architecture.md', 5), ('docs/server.md', 4)):
    x = np.asarray(m.encode(open(S + '/big/next/' + f).read(), False)).astype('i4')
    for i in range(0, min(len(x) - 400, most * 1400), 1400): jobs.append((f'z-{os.path.basename(f)[:-3]}-{i // 1400}', x[i:i + 1464]))
print(len(jobs), 'texts', sum(len(x) for _, x in jobs), 'tokens', flush=True); n = 0
for name, k in jobs:
    if os.path.exists(f'{HERE}more/best-{name}.npz'): continue
    a = m.session(4096); X, Y = [], []
    for i in range(0, len(k), 200): (x, y), = zd.run([(a, k[i:i + 200])], states=True); X.append(x); Y.append(y.astype('f2'))
    X = np.concatenate(X); np.concatenate(Y).tofile(f'{HERE}more/s-{name}.f16'); k[:64].tofile(f'{HERE}more/p-{name}.i32'); k.tofile(f'{HERE}more/t-{name}.i32'); a.close(); n += len(k)
    I, C = zip(*(m.select(X[i:i + 256], 64, True) for i in range(0, len(X), 256))); np.savez(f'{HERE}more/best-{name}.npz', ids=np.concatenate(I).astype('i4'), score=np.concatenate(C).astype('f4'))
    if time.time() - t0 > 500 or os.path.exists(HERE + 'stop'): break
print(n, 'tokens', round(time.time() - t0, 1), 's')
