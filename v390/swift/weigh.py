"""weigh.py FOLDER NAME ...: the thin matrices of a fine-tuning from published bfloat16 numbers. Numbers with small steps show the change, those with large steps show it sometimes: for every size of the
step we measure which part of the change is left on average (slope), and how much noise lies on it, and give the numbers their weight. A twentieth is left out for a test. RANKS, DEVICE"""
import os, sys, time, torch
start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); dev = os.environ.get('DEVICE', 'cuda' if torch.cuda.is_available() else 'cpu'); torch.manual_seed(0)
def solve(X, Y, W, D, damp=1e-3):
    """X, so that X Y^T is near D with the weights W"""
    r = Y.shape[1]; i, j = torch.triu_indices(r, r, device=Y.device); two = Y[:, i] * Y[:, j]; eye = torch.eye(r, device=Y.device)
    for a in range(0, len(X), 1024):
        w = W[a:a + 1024]; G = torch.zeros(len(w), r, r, device=Y.device); g = w @ two; G[:, i, j] = g; G[:, j, i] = g; X[a:a + 1024] = torch.linalg.solve(G + (G.diagonal(dim1=1, dim2=2).mean(1)[:, None, None] * damp + 1e-30) * eye, ((w * D[a:a + 1024]) @ Y)[..., None])[..., 0]
    return X
def even(U, V): a, x = torch.linalg.qr(U); b, y = torch.linalg.qr(V); u, s, w = torch.linalg.svd(x @ y.T); return a @ u * s.sqrt(), b @ w.T * s.sqrt(), s
def classes(b): return ((b.view(torch.int16).int() & 0x7fff) >> 7).clamp(min=100) - 100
def look(d, p, e, use):
    """For every class of steps: the part of the change that is left, the noise, the numbers"""
    out = []
    for x in range(int(e.max()) + 1):
        t = (e == x) & use; pp = p[t].square().sum(); c = (d[t] * p[t]).sum() / pp.clamp(min=1e-30); out.append((c.item(), (d[t] - c * p[t]).square().mean().item() if t.any() else 0., int(t.sum())))
    return out
def fit(a, b, r, rounds=8, say=True, test=.05):
    d, e = a.float() - b.float(), classes(b); s = d[e <= max(int(e.max()) - 12, 0)].square().mean().sqrt().item() or d.square().mean().sqrt().item(); step = torch.exp2(e.float() + 100 - 134)
    out = torch.rand(d.shape, device=d.device) < test; use = ~out; W = ((step < s) & use).float(); raw = D = d / s; U = torch.randn(d.shape[0], r, device=d.device); V = torch.randn(d.shape[1], r, device=d.device)
    for i in range(rounds):
        for k in range(4 if i else 8): U = solve(U, V, W, D); V = solve(V, U, W.T, D.T)
        U, V, z = even(U, V); P = U @ V.T; h = look(raw, P, e, use)
        c = torch.tensor([max(x[0], 0) if x[2] > 2000 else 0. for x in h], device=d.device); n = torch.tensor([x[1] + 1e-3 for x in h], device=d.device); W = (c * c / n)[e] * use; D = raw / c.clamp(min=.02)[e]
    return U * s**.5, V * s**.5, z * s, h, s, (D * s, W, out)
if __name__ == '__main__':
    for name in sys.argv[2:]:
        a, b = (x.to(dev) for x in torch.load(f'{sys.argv[1]}/{name}.pt'))
        for r in map(int, os.environ.get('RANKS', '4,8,16,32').split(',')):
            U, V, z, h, s, (D, W, out) = fit(a, b, r); P = U @ V.T; w = torch.where(out, 1., 0.) * W.max() if False else None
            c = torch.tensor([max(x[0], 0) for x in h], device=dev); n = torch.tensor([x[1] + 1e-3 for x in h], device=dev); w = (c * c / n)[classes(b)]; q = w * out; gain = 1 - (q * (D - P).square()).sum() / (q * D.square()).sum(); noise = (q * (n / (c * c).clamp(min=1e-9))[classes(b)] * s * s).sum() / (q * D.square()).sum()
            log(f'{name} {tuple(a.shape)} rank {r}: usual change {s:.2e}; of the numbers left out {gain:.4f} explained, the noise is {noise:.4f}; thin change {P.square().mean().sqrt():.3e}, values', ' '.join(f'{v:.4f}' for v in z.tolist()[:40]))
        log('  by step: ' + ', '.join(f'2^{x - 34}: {c:.2f} {n**.5:.2f}' for x, (c, n, k) in enumerate(h) if k > 2000))
