"""first.py: where does the error of the first layer come from? The steps of compress() for a small random model, one after the other, on a processor.
PYTHONPATH: python, tests and large of the branch mini"""
import sys, tempfile, numpy as np, torch
from pathlib import Path
import test_minicpm, minicpm, compress as tool
from compress import *
far = lambda a, b: float((a - b).square().sum() / b.square().sum())
with tempfile.TemporaryDirectory() as d:
    test_minicpm.original(Path(d)); ids = torch.as_tensor(np.random.default_rng(3).integers(0, 544, (64, 96)))
    files = minicpm.Files(d); tool.statistics(files, ids[:32], d + '/s.pt')
    net = files.net(96); S = tool.Statistics(torch.load(d + '/s.pt'), net)
    class o: damp, pull, lam, table, dense = .1, .3, .5, 1e-6, 1.5
    step = 1e-6
    table = files('model.embed_tokens.weight').float()[:, S.resid]
    likely = S.S['p'].clamp(min=0) + 4e-6
    first = Table(table, S.whole('emb'), likely, o); print('table', far(first.table(), table))
    X = table[ids.flatten()]; Y = first.table()[ids.flatten()]
    for i, L in Loader(files, net, range(2)):
        s = S.layer(i); print('before the new order', far(layer(net, L, X[:, S.resid.argsort()])[:, S.resid], X)); before = layer(net, L, X[:, S.resid.argsort()])[:, S.resid]
        L.reorder(net, S.resid, s['value'], s['hidden']); after = layer(net, L, X); print(i, 'the order changes', far(after, before))
        x = X / net.rms(X) * L.n1; y = x @ L.A
        def product(x, y, W0, imp, pull):
            m = Sums(*W0.shape); m.add(x, y); xx, xy, mx, my = m.moments(); W, U = fit(xx[None], xy[None], W0[None], o.damp, pull); print('   fit', far(x @ W[0], x @ W0), far(W[0], W0), end=' ')
            p = Matrix(W, U, o.dense * step * U.diagonal(dim1=1, dim2=2), (.5 / imp.sqrt())[None], o.lam); print('rounded', far(p.w(), W[0]), 'largest', int(p.q.abs().max()), 'kinds', p.kind.unique().tolist(), end=' ')
            p.center(mx[None], my[None]); print('product', far(p(x), y)); return p
        fa = product(x, y, L.A, fisher(s['ga']), o.damp); h = net.attention(y, L); fo = product(h, h @ L.O, L.O, fisher(s['go']), o.pull)
        q, k, v, *more = net.split(y, L); width = widths(S, 2, 8)[0][i]
        print('   cache', [far(cached(a, u, width[:, j]), a) for j, (a, u) in enumerate(zip((k, v), s['shape']))], 'attention', far(net.attention(fa(x), L), h))
        z = X + h @ L.O; z = z / net.rms(z) * L.n2; X = after
        if L.R is None:
            y = z @ L.m(0); m = product(z, y, L.m(0), fisher(s['gm'][0]), o.damp); g = gated(y); product(g, g @ L.d(0), L.d(0), fisher(s['gd'].sum(0)), o.pull)
