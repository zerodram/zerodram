"""where.py W: the states of the finished file of Muse in the engine beside those that the compressor had. First the vectors of the layers, whether half precision can hold them; then files with only the first layers, with the kernels of this processor and with
the plain ones; then the whole file after some layers"""
import os, pickle, subprocess, sys, time
import numpy as np
import zerodram as zd
from zerodram.large import write_large
W = sys.argv[1]; P = W + '/layers'; t0 = time.time()
def log(*x): print(f'{time.time() - t0:5.0f} s ', *x, flush=True)
want = ['*.pickle', 'first.npy', 'last.npy', 'after.npz', 'after-*.npy', '0-*.npy', '1-*.npy']; name = os.path.basename(W)
subprocess.run(['hf', 'download', os.environ['KEEP'], *sum((['--include', f'{name}/layers/{x}'] for x in want), []), '--local-dir', os.path.dirname(W)], stdout=subprocess.DEVNULL, check=True)
log('what the compressor left:', len(os.listdir(P)), 'files'); get = lambda x: pickle.load(open(f'{P}/{x}.pickle', 'rb'))
for i in (0, 1, 2, 3, 10, 17, 18, 26, 27, 40, 50, 51):
    l = get(i); say = []
    for k in 'n1 z1 n2 z2 ao zo zd nq nk c1 c2'.split():
        x = np.abs(np.asarray(l[k], 'd')).ravel(); h = np.abs(np.asarray(l[k]).astype('f2').ravel()).astype('d'); bad = int((~np.isfinite(h)).sum()), int(((h < 6.1e-5) & (x > 0)).sum())
        say.append(f'{k} {x.min():.1e} {np.median(x):.1e} {x.max():.1e}' + (f' BAD {bad}' if any(bad) else ''))
    log(f'layer {i}:', ', '.join(say))
m = get('whole'); log({k: (v if not hasattr(v, 'shape') and not isinstance(v, tuple) else 'numbers') for k, v in m.items()})
for k in 'norm', 'input': x = np.abs(m[k]); log(k, f'{x.min():.1e} {np.median(x):.1e} {x.max():.1e}')
for k, f in ('table', 'last'), ('first', 'first'):
    x = np.abs(m[k][1]); log(k, 'scale', f'{x.min():.1e} {np.median(x):.1e} {x.max():.1e}', 'order is a permutation:', len(np.unique(m[k][2])) == len(m[k][2])); m[k] = np.load(f'{P}/{f}.npy', mmap_mode='r'), *m[k]
wide = lambda x: (np.asarray(x).view('<u2').astype('<u4') << 16).view('<f4')
z = np.load(f'{P}/after.npz'); ids = z['ids'][0][:48].astype(int); D = len(m['norm']); own = {i: wide(np.load(f'{P}/after-{i}.npy', mmap_mode='r')[:48]) for i in (1, 13, 25, 37, 49)}
log('first token', int(ids[0]), 'sizes of the states of the compressor after some layers:', {i: f'{np.sqrt((x[1:]**2).mean()):.2e}' for i, x in own.items()})
def far(a, b): return f'{np.median(np.abs(a - b).max(1) / np.abs(b).max(1)):.3f}, angle {np.median((a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1))):.4f}'
q, _, scale, order = m['first']; back = np.empty(len(order), int); back[order] = np.arange(len(order)); x0 = np.stack([q[:, back[t]] * m['input'].astype('d') * scale[back[t]] for t in ids]); log('size of the vectors of the tokens', f'{np.sqrt((x0**2).mean()):.2e}')
layers = []
for i in 0, 1: l = get(i); layers.append(l | dict(ready=[(np.load(f'{P}/{i}-{j}.npy', mmap_mode='r'), *x) for j, x in enumerate(l['ready'])]))
unit = lambda x: x / np.sqrt((x * x).mean(1, keepdims=True) + m['eps'])
for n in 2, 1:
    p = f'{W}/first-{n}.zdram'; write_large(p, m | dict(layers=layers[:n]), (), 2048, None, None, os.cpu_count())
    for flags, how in (0, 'the kernels of this processor'), (2, 'plain'):
        with zd.Model(p, os.cpu_count(), flags) as e, e.session(200) as s: h = zd.run([(s, ids)])[0] / m['norm']
        log(f'{n} layers, {how}: size {np.sqrt((h * h).mean()):.2f}, from the vectors of the tokens', far(h, unit(x0)), '| from the state of the compressor after layer 1:', far(h, unit(own[1])))
with zd.Model(W + '/muse.zdram', os.cpu_count()) as e:
    e.flare(W + '/muse.scout')
    with e.session(200) as s: x = np.asarray(s.append(ids, states=len(ids))[1]).reshape(len(ids), -1, D)
    for j, i in enumerate((1, 13, 25, 37, 49)): log(f'the whole file after layer {i}:', far(x[:, j], own[i]), f'size {np.sqrt((x[1:, j]**2).mean()):.2e}')
