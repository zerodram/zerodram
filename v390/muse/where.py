"""where.py W ORIGINAL: the states of the finished file of Muse in the engine beside those that the compressor had, after some layers. Then files with only the first one or two layers, with the kernels of this processor and with the plain ones"""
import os, pickle, subprocess, sys, time
import numpy as np, torch
import zerodram as zd
sys.path.insert(0, os.environ['LARGE'])
import glimmer
from glimmer import *  # the kept state names the classes of the program that wrote it
from glimmer import CLOSED, GATED, Glimmer, Rate, Source, Words
from zerodram.large import write_large
W, ORIGINAL = sys.argv[1:3]; P = W + '/layers'; t0 = time.time(); AFTER = 1, 13, 25, 37
def log(*x): print(f'{time.time() - t0:5.0f} s ', *x, flush=True)
want = [x for x in ('state.pt', 'first.npy', 'last.npy', '0-*.npy', '1-*.npy', *(f'after-{i}.npy' for i in AFTER))]; name = os.path.basename(W)
subprocess.run(['hf', 'download', os.environ['KEEP'], *sum((['--include', f'{name}/layers/{x}'] for x in want), []), '--local-dir', os.path.dirname(W)], stdout=subprocess.DEVNULL, check=True)
wide = lambda x: (np.array(x).view('<u2').astype('<u4') << 16).view('<f4')
ids = np.load(W + '/texts.npz')['train'][0][:48].astype(int); own = {i: wide(np.load(f'{P}/after-{i}.npy', mmap_mode='r')[:48]) for i in AFTER}; D = own[1].shape[1]
def size(x): return f'{np.sqrt((np.asarray(x, "d")**2).mean()):.2e}'
log('ids', ids[:6].tolist(), 'the compressor after some layers:', {i: size(x[1:]) for i, x in own.items()}, 'first token', {i: size(x[:1]) for i, x in own.items()})
def far(a, b):
    a, b = a.astype('d'), b.astype('d'); d, c = np.abs(a - b).max(1) / np.abs(b).max(1), (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1))
    return f'far {np.median(d[1:]):.3f}, cosine {np.median(c[1:]):.4f} (first token {d[0]:.3f}, {c[0]:.4f})' if len(a) > 1 else f'far {d[0]:.3f}, cosine {c[0]:.4f}'
with zd.Model(W + '/muse.zdram', os.cpu_count()) as e:
    e.flare(W + '/muse.scout')
    with e.session(200) as s: x = np.asarray(s.append(ids, states=len(ids))[1]).reshape(len(ids), -1, D)
    for j, i in enumerate((1, 13, 25, 37, 49)): log(f'the whole file after layer {i}: size {size(x[1:, j])}', *([far(x[:, j], own[i])] if i in own else []))
    whole = x[:, 0].copy()
source = Source(ORIGINAL); net = Glimmer(source, 1024); c = source.config['text_config']; begin, (first, second, by, *_) = torch.load(P + '/state.pt', weights_only=False, map_location='cpu'); f = lambda x: x.cpu().numpy()
log('state of layer', begin, 'window', net.window, 'free', net.free, 'least', net.least, 'eps', net.eps, 'heads', net.H, net.G, net.HD)
part = lambda w, by=1: (np.load(f'{P}/{w}.npy', mmap_mode='r'), *(lambda k, s, o: (k, s * by, o))(*(first if w == 'first' else second).parts()[1:]))
m = dict(kv=net.G, heads=net.H, head=net.HD, hidden=c['intermediate_size'], eps=net.eps, speed=net.speed, top=0, window=net.window, ways=GATED | CLOSED, muse=dict(least=net.least, cap=net.cap, free=net.free), norm=np.ones(D), input=f(first.a), first=part('first'), table=part('last', net.by))
q, _, scale, order = m['first']; back = np.empty(len(order), int); back[order] = np.arange(len(order)); x0 = np.stack([q[:, back[t]] * m['input'].astype('d') * scale[back[t]] for t in ids]); log('vectors of the tokens', size(x0), 'the first one', size(x0[:1]))
unit = lambda x: x.astype('d') / np.sqrt((x.astype('d')**2).mean(1, keepdims=True) + m['eps']); layers = []
for i in 0, 1: l = pickle.load(open(f'{P}/{i}.pickle', 'rb')); layers.append(l | dict(ready=[(np.load(f'{P}/{i}-{j}.npy', mmap_mode='r'), *x) for j, x in enumerate(l['ready'])]))
for n in 2, 1:
    p = f'{W}/first-{n}.zdram'; write_large(p, m | dict(layers=layers[:n]), (), 2048, None, None, os.cpu_count())
    for flags, how in (0, 'the kernels of this processor'), (2, 'plain ones'):
        with zd.Model(p, os.cpu_count(), flags) as e, e.session(200) as s: h = zd.run([(s, ids)])[0]
        log(f'{n} layers, {how}: size {size(h)} | beside the vectors of the tokens', far(h, unit(x0)), '| beside the compressor after layer 1:', far(h, unit(own[1])), '| beside the whole file', far(h, unit(whole)))
