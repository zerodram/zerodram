"""rank.py FOLDER LAYER-NAME ...: is what the fine-tuning has added a product of two thin matrices? The published numbers are bfloat16, so small weights show the change exactly and large ones hide it.
Thin factors are fitted to the entries that show it, a tenth of them is left out, and what the factors say about these is compared with what they are. FOLDER: of delta.py with save"""
import sys, time, torch
start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); torch.set_num_threads(1); torch.manual_seed(0)
for name in sys.argv[2:]:
    a, b = torch.load(f'{sys.argv[1]}/{name}.pt'); a, b = a.float(), b.float()
    if a.shape[0] > a.shape[1]: a, b = a.T, b.T
    a, b = a[:, :2048].contiguous(), b[:, :2048].contiguous(); d = a - b; step = torch.exp2(torch.floor(torch.log2(torch.maximum(a.abs(), b.abs()).clamp(min=1e-30))) - 7)
    tiny = step <= step.flatten().sort().values[d.numel() // 50]; s = d[tiny].square().mean().sqrt().item()  # the usual size of a change where nothing is hidden
    for q in (.02, .05, .1, .2, .4): t = step <= step.flatten().sort().values[int(d.numel() * q) - 1]; log(f'{name} smallest {q:.2f}: step at most {step[t].max():.2e}, change {d[t].square().mean().sqrt():.3e}, same {(d[t] == 0).float().mean():.3f}')
    seen = step < 1.0 * s; out = seen & (torch.rand(d.shape) < .1); use = seen & ~out; log(f'{name} {tuple(d.shape)} usual change {s:.3e}, weights {b.square().mean().sqrt():.3e}; seen {seen.float().mean():.3f} of the entries; largest change {d.abs().max():.2e}')
    for r in (4, 16, 32, 64):
        n, m = d.shape; V = torch.randn(m, r) * s**.5; U = torch.zeros(n, r); lam = 1e-3
        for it in range(12):
            for X, Y, M, D in ((U, V, use, d), (V, U, use.T, d.T)):
                for i in range(0, len(X), 64):
                    w = M[i:i + 64].float(); G = torch.einsum('bj,jr,js->brs', w, Y, Y); h = (w * D[i:i + 64]) @ Y; e = G.diagonal(dim1=1, dim2=2).mean(1) * .02 + 1e-20
                    X[i:i + 64] = torch.linalg.solve(G + e[:, None, None] * torch.eye(r), h[..., None])[..., 0]
        p = U @ V.T; miss = lambda t: 1 - ((d - p)[t].square().sum() / d[t].square().sum()).item(); log(f'{name} rank {r:3d}: explains {miss(use):.3f} of what it has seen, {miss(out):.3f} of the rest')
