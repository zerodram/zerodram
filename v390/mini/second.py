"""second.py STEP DENSE TABLE [LAYERS]: compress() itself for the small random model of the test, with a line for every matrix: how far the fit is from the
original weights, and how far the rounding goes from the fit. PYTHONPATH as for first.py"""
import sys, tempfile, types, numpy as np, torch
from pathlib import Path
import test_minicpm, minicpm, compress as tool
far = lambda a, b: float((a - b).square().sum() / b.square().sum())
fit, Matrix = tool.fit, tool.Matrix
def told(xx, xy, W0, damp, pull):
    W, U = fit(xx, xy, W0, damp, pull); print(f'   fit {tuple(W0.shape)} from the original {far(W, W0):.2e}', 'eigenvalues', *(f'{float(x):.2e}' for x in torch.linalg.eigvalsh(xx[0])[[0, len(xx[0]) // 2, -1]]), end=' '); return W, U
class Loud(Matrix):
    def __init__(self, W, U, a, c, lam, fixed=False):
        W0 = W.clone(); super().__init__(W, U, a, c, lam, fixed); print(f'rounded {far(torch.stack([self.w(e) for e in range(len(W0))]), W0):.2e}, largest {int(self.q.abs().max())}', end=' ')
    def center(self, x, y, zero=None):
        out = super().center(x, y, zero); print(f'bias {float(self.b.square().mean().sqrt()):.2e} beside {float(y.square().mean().sqrt()):.2e}'); return out
tool.fit, tool.Matrix = told, Loud
with tempfile.TemporaryDirectory() as d:
    test_minicpm.original(Path(d)); text = np.random.default_rng(3).integers(0, 544, (104, 96)); files = minicpm.Files(d)
    tool.statistics(files, text[64:96], d + '/s.pt')
    o = types.SimpleNamespace(layers=int(sys.argv[4]) if len(sys.argv) > 4 else 1, share=0, parts=None, tune=None, step=float(sys.argv[1]), dense=float(sys.argv[2]), table=float(sys.argv[3]), fast=False, floor=4e-6, router=.125, cache=8, lam=.5,
                              damp=.1, pull=.3, prior=16, correct=1, group=16, every=1, keep=None, rows=64)
    tool.compress(files, torch.load(d + '/s.pt'), text[:64], text[96:], ['one'] * 4 + ['two'] * 4, o)
