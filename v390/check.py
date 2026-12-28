"""Checks on the graphics card: the harm that settle() reports is the one of its numbers; the way back through the layers agrees with small steps"""
from oss import *
def spd(N, k, seed): g = torch.Generator(dev).manual_seed(seed); x = torch.randn(N, 3 * k, k, device=dev, generator=g) * torch.logspace(0, -1.5, k, device=dev); r = torch.randn(k, k, device=dev, generator=g); x = x + .3 * x @ r / k**.5; return x.transpose(1, 2) @ x / (3 * k)
def test():
    N, k, n = 3, 192, 96; g = torch.Generator(dev).manual_seed(1); W = torch.randn(N, k, n, device=dev, generator=g) * .02; MX, MY = spd(N, k, 2), spd(N, n, 3); U = torch.stack([factor(m, .05) for m in MX]); V = torch.stack([factor_even(m, .05) for m in MY]); damp = lambda m, d: m + torch.eye(len(m), device=dev) * d * m.diagonal().mean(); even = lambda m, d: m + torch.diag(m.diagonal() * d)
    for c0, name in ((.004, 'coarse'), (.0005, 'fine')):
        v = V.diagonal(dim1=1, dim2=2); c = c0 * v / gmean(v)[:, None]; bit = torch.full((N,), 1e-7, device=dev)
        for two in (True, False):
            q, kind, total = settle(W, U, c, bit, V if two else None, None if two else 1 / v); E_ = W - q.float() * c[:, None]; b = (kind & 15).float().mean()
            for i in range(N):
                my = even(MY[i], .05) / 1.05 if two else torch.diag(1 / v[i]**2); want = float(((E_[i].T.double() @ damp(MX[i], .05).double() @ E_[i].double()) * my.double()).sum()); plain = (W[i] / c[i] / 2).round() * 2 * c[i]; e = W[i] - plain; other = float(((e.T.double() @ damp(MX[i], .05).double() @ e.double()) * my.double()).sum())
                print(f'{name} two={two}: harm {float(total[i]):.5g}, by its numbers {want:.5g}; steps of two {other:.5g}; bits {float(b):.2f}', 'OK' if abs(float(total[i]) / want - 1) < 2e-3 else 'WRONG')
        t = (2 + (kind >> 4)).repeat_interleave(4, 1).repeat_interleave(32, 2); y = (q / t - 1) / 2; b = (kind & 15).repeat_interleave(4, 1).repeat_interleave(32, 2); ok = ((y == y.round()) & (y >= -2.**(b - 1)) & (y < 2.**(b - 1)) | (b == 0) & (q == 0)).all(); print('numbers fit their kinds:', bool(ok))
def back(l0=20, count=3):
    f = Files(); z = np.load(sys.argv[1]); first = z['first'][:count + 1]; n = int(first[-1]); ids = torch.from_numpy(z['ids'][:n].astype('i8')); say = torch.zeros(n, dtype=torch.bool, device=dev); emb = f.raw('model.embed_tokens.weight'); x = emb[ids].float().to(dev); t = Texts(np.diff(first)); A = {}
    for a, b, p in zip(first[:-1], first[1:], z['prompt']): say[a + p - 1:b - 1] = True
    kept = WORK + '/x0.pt'
    if os.path.exists(kept): x = torch.load(kept).to(dev)
    for l in range(l0 if os.path.exists(kept) else 0, L):
        A[l] = Layer(f, l)
        if l == l0: x0 = x; torch.save(x.cpu(), kept)
        x, _, best, _ = forward(A[l], t, x)
        if l < l0: del A[l]
        else: A[l].fixed = best  # without the jumps from one expert to another
    last = Last(f); w = ids.roll(-1).to(dev); surprise = -last.scores(x).log_softmax(1).gather(1, w[:, None])[:, 0]; print(f'{n} rows; mean surprise of what the model wrote {float(surprise[say].mean()):.3f}, of the rest {float(surprise[~say].mean()):.3f}'); score = lambda x: float((last.scores(x).double().log_softmax(1).gather(1, w[:, None])[:, 0] * say).sum())
    y = x; p = last.scores(y).softmax(1); G = (unit_back(y, (last.W[w].float() - (p @ last.W.float())) * last.norm) * say[:, None])[None]; xs = [x0]
    for l in range(l0, L): xs.append(forward(A[l], t, xs[-1])[0])
    for l in reversed(range(l0, L)): G = backward(A[l], t, xs[l - l0], G)
    g = torch.Generator(dev).manual_seed(0); size_ = x0.square().mean(1, keepdim=True).sqrt()
    for way in ('along the change', 'anywhere'):
        for by in (1e-3, 1e-4, 1e-5):
            d = (G[0] / G[0].square().mean(1, keepdim=True).sqrt().clamp(min=1e-30) if way != 'anywhere' else torch.randn(x0.shape, device=dev, generator=g)) * size_ * by; r = []
            for sign in (1, -1):
                y = x0 + sign * d
                for l in range(l0, L): y = forward(A[l], t, y)[0]
                r.append(score(y))
            print(f'{way}, step {by}: change {(r[0] - r[1]) / 2:.5g}, by the way back {float((G[0] * d).sum()):.5g}')
def weights():
    """The weights of an expert against a plain way to read them"""
    f = Files(); a = Layer(f, 5); value = torch.tensor([0, .5, 1, 1.5, 2, 3, 4, 6, 0, -.5, -1, -1.5, -2, -3, -4, -6], device=dev)
    for b, s in a.part: x = torch.stack([b[3] & 15, b[3] >> 4], -1).flatten(-2).long(); want = (value[x] * torch.exp2(s[3].float() - 127)[..., None]).flatten(-2); print('weights of an expert:', bool((unpack(b[3], s[3]).float() == want).all()), float(want.abs().max()))
    torch.cuda.synchronize(); t = time.time()
    for _ in range(100): unpack(b[3], s[3])
    torch.cuda.synchronize(); print(f'{(time.time() - t) * 10:.3f} ms for a matrix of 8.3 million')
if len(sys.argv) > 1: back()
else: test(); weights()
