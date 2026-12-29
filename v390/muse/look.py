"""look.py MODEL TEXTS.npz FOLDER: what is it that makes the statistics of Muse odd? Eight texts as they are, and the same without <|begin_of_text|>: the loss of each, how the gradients of the tokens are spread, and the bits that the matrices need."""
import os
import sys

import numpy as np
import torch

sys.path[:0] = [os.environ['LARGE']]
import glimmer
from glimmer import Glimmer, Source, backward, ends, forward
from compress import dev, log

source, ids = Source(sys.argv[1]), np.load(sys.argv[2])['train'][-8:, :1024]
net = Glimmer(source, 1024)
raw = np.concatenate([ids[:, 1:], ids[:, 1:2]], 1)
folder = sys.argv[3]
os.makedirs(folder, exist_ok=True)
state, S = forward(source, net, torch.as_tensor(np.concatenate([ids, raw]), device=dev).long(), folder)
r = state.float().square().mean(-1).sqrt().view(16, -1)
log('size of the last states: first token', ' '.join(f'{x:.1f}' for x in r[:, 0].tolist()), 'median of the others', ' '.join(f'{x:.1f}' for x in r[:, 1:].median(1)[0].tolist()))
g = ends(source, net, torch.as_tensor(np.concatenate([ids, raw]), device=dev).long(), state, S)
show = lambda x: ' '.join(f'{v:.2e}' for v in x.quantile(torch.tensor([.1, .5, .9, .99, .999, 1.], device=dev)).tolist())
log('gradients after the last layer, mean squares, quantiles .1 .5 .9 .99 .999 1:', show(g.square().mean(-1)))
# The same way back for both halves. After every layer: how the gradients are spread
half = 8 * 1024
for name, part in ('with a beginning', slice(0, half)), ('without', slice(half, None)):
    sub = {k: v for k, v in S.items() if isinstance(k, tuple)}
    here = f'{folder}/{part.start}'
    os.makedirs(here, exist_ok=True)
    for i in range(net.count):
        np.save(f'{here}/{i}.npy', np.load(f'{folder}/{i}.npy', mmap_mode='r')[part])
    x, seen = g[part].clone(), []
    load = glimmer.load

    def watched(*a):
        for i, L in load(*a):
            if i % 4 == 3:
                p = x.square().mean(-1)
                seen.append(i)
                log(f'{name}: gradients after layer {i}:', show(p), 'first tokens', f'{p.view(8, -1)[:, 0].mean():.2e}')
            yield i, L
    glimmer.load = watched
    try:
        backward(source, net, x, sub, here)
    finally:
        glimmer.load = load
