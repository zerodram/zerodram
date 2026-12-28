"""bayes.py FOLDER NAME ...: the thin matrices of a fine-tuning from bfloat16 numbers before and after it, and how thin they are.
A number with a small step shows its change exactly, one with a large step only now and then, and then mostly if it was odd (ties go to even numbers). For every size of the step and both parities we
measure which part of the change is left on average and how much noise lies on it. The change is U V^T; both get the usual prior of a Bayesian factorisation with one size for every direction, so
directions that the numbers do not support vanish by themselves. A twentieth of the numbers is left out: they give the noise and the test"""
import os, sys, time, torch
start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); dev = os.environ.get('DEVICE', 'cuda' if torch.cuda.is_available() else 'cpu')
def classes(b): i = b.view(torch.int16).int() & 0x7fff; return ((i >> 7).clamp(min=100) - 100) * 2 + (i & 1)
def side(Y, S, W, T, alpha):
    """Means [n, r] and covariances [n, r, r] of the rows of one factor. Y, S: those of the other. T: what the product should be, W: its weights"""
    r = Y.shape[1]; i, j = torch.triu_indices(r, r, device=Y.device); two = Y[:, i] * Y[:, j] + S[:, i, j]; X, C = [], []
    for a in range(0, len(W), 2048):
        w = W[a:a + 2048]; G = torch.empty(len(w), r, r, device=Y.device); g = w @ two; G[:, i, j] = g; G[:, j, i] = g; G.diagonal(dim1=1, dim2=2).add_(alpha); c = torch.cholesky_inverse(torch.linalg.cholesky(G)); X.append((c @ ((w * T[a:a + 2048]) @ Y)[..., None])[..., 0]); C.append(c)
    return torch.cat(X), torch.cat(C)
def turn(U, A, V, B):
    """The same product with factors whose second moments are the same diagonal matrix"""
    a, b = (U.T @ U + A.sum(0)).double(), (V.T @ V + B.sum(0)).double(); L = torch.linalg.cholesky(a); s, Q = torch.linalg.eigh(L.T @ b @ L); s, Q = s.flip(0).clamp(min=1e-30), Q.flip(1); X = torch.linalg.solve_triangular(L.T, Q, upper=True) * s**.25; Y = (L @ Q) * s**-.25
    X, Y = X.float(), Y.float(); return U @ X, X.T @ A @ X, V @ Y, Y.T @ B @ Y, s.sqrt().float()
def bayes(a, b, r=32, rounds=30, test=.05, say=None, seed=0):
    """U [n, r], V [m, r] and the sizes of the directions, their number, which part of the change the published numbers have, the change of the numbers left out that is explained where the steps are small"""
    gen = torch.Generator(a.device).manual_seed(seed); d, e = a.float() - b.float(), classes(b); top = int(e.max()) + 1; small = e <= max(top - 24, 1); s = d[small].square().mean().sqrt(); d = d / s; step = torch.exp2((e >> 1).float() + 100 - 134) / s; out = torch.rand(d.shape, device=d.device, generator=gen) < test
    n, m = d.shape; W, T = ((step < 1) & ~out).float() * 10, d; rnd = lambda k: torch.randn(k, r, device=d.device, generator=gen) * .1; U, V = rnd(n), rnd(m); A = B = torch.zeros(1, r, r, device=d.device); A, B = A.expand(n, r, r), B.expand(m, r, r); alpha = torch.ones(r, device=d.device); eo = e[out].long(); do = d[out]
    for i in range(rounds):
        U, A = side(V, B, W, T, alpha); V, B = side(U, A, W.T, T.T, alpha); U, A, V, B, size = turn(U, A, V, B); alpha = (n + m) / (2 * size).clamp(min=1e-12)
        if i >= 3:
            P = U @ V.T; po = P[out]; add = lambda x: torch.zeros(top, device=d.device).index_add_(0, eo, x); k, pp = add(torch.ones_like(po)), add(po * po); c = (add(do * po) / pp.clamp(min=1e-9)).clamp(min=0, max=2.5); noise = add((do - c[eo] * po).square()) / k.clamp(min=1); ok = (k > 200) & (c * c * pp > 9 * noise.clamp(min=1e-4)); c = torch.where(ok, c, 0.); noise = noise.clamp(min=2e-3)
            W = (c * c / noise)[e.long()] * ~out; T = d / c.clamp(min=.02)[e.long()]
        if say and i % say == say - 1: log(f'   round {i + 1}: {int((size > 1e-3 * size[0]).sum())} directions', ' '.join(f'{x:.2f}' for x in size.tolist()[:40]))
    P = U @ V.T; t = out & (step < .5); good = 1 - ((d - P)[t].square().sum() / d[t].square().sum()).item(); whole = ((d * P).sum() / P.square().sum()).item()
    return U * s**.5, V * s**.5, (size * s).cpu(), int((size > 1e-3 * size[0]).sum()), whole, good, (c.cpu(), noise.cpu(), s.item())
if __name__ == '__main__':
    r = int(os.environ.get('RANK', 32))
    for name in sys.argv[2:]:
        a, b = (x.to(dev) for x in torch.load(f'{sys.argv[1]}/{name}.pt')); t = time.time(); U, V, size, many, whole, good, (c, noise, s) = bayes(a, b, r, int(os.environ.get('ROUNDS', 30)), say=10)
        log(f'{name} {tuple(a.shape)}: {many} directions, explain {good:.4f} of the change where it shows, the published numbers have {whole:.3f} of it; usual change {s:.2e}, thin change {(U @ V.T).square().mean().sqrt():.2e}, {time.time() - t:.0f} s')
        log('   left of the change, odd and even:', ' '.join(f'2^{x // 2 - 34}: {c[x + 1]:.2f} {c[x]:.2f}' for x in range(0, len(c) - 1, 2) if c[x + 1] > 0))
