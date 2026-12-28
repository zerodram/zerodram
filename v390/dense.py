"""Rounds the two matrices of the attention of a layer so that all errors do the same harm: queries, keys and values together, and the last one. The rounding with a trellis is
large/round.cu of the project. dense.py LAYERS SIGMA,..: tells what that does in the texts that were not used. The numbers stand as in the engine's file: see model() in large/gptoss.py. seen: v390/inputs.npz"""
from light import *
CU = os.environ.get('ENGINE', '/content/z') + '/large/round.cu'; SPLIT = [HE * HD, KV * HD, KV * HD]; turned = np.arange(HD // 2).reshape(-1, 16); turned = np.stack([turned, turned + HD // 2], 1).ravel(); heads_ = lambda n: (np.arange(n)[:, None] * HD + turned).ravel()
PLACE = torch.from_numpy(np.concatenate([heads_(HE), HE * HD + heads_(KV), HE * HD + KV * HD + np.arange(KV * HD)])).to(dev)  # columns of q, k, v in the file
class Trellis(ctypes.Structure): _fields_ = [(x, ctypes.c_void_p) for x in ('W', 'U', 'a', 'c', 'q', 'err', 'kind')] + [(x, ctypes.c_int) for x in ('E', 'k', 'n', 'first')] + [(x, ctypes.c_float) for x in ('lam', 'block')]
def trellis(W, U, c, lam=.5, block=8.):
    """W [k, n] ~ q / 4 * c. Returns the numbers q and the kinds of the blocks"""
    so = WORK + '/round.so'
    if not os.path.exists(so): subprocess.run(['nvcc', '-O3', '-shared', '-Xcompiler', '-fPIC', '-o', so, CU], check=True)
    lib = ctypes.CDLL(so); W = W.clone().contiguous()[None]; U = U.contiguous(); k, n = W.shape[1:]; a, c = torch.ones(1, k, device=dev), c.contiguous(); q, kind, err = torch.empty(1, k, n, dtype=torch.int16, device=dev), torch.empty(1, k // 4, n // 32, dtype=torch.uint8, device=dev), torch.empty(1, 64, n, device=dev)
    for f in range(0, k, 64):
        j = Trellis(*(x.data_ptr() for x in (W, U, a, c, q, err, kind)), 1, k, n, f, lam, block); assert not lib.zg_round(ctypes.byref(j)); e = f + 64
        if e < k: W[:, e:].baddbmm_(U[None, f:e, e:].transpose(1, 2), err, alpha=-1)
    return q[0], kind[0]
class Dense:
    def __init__(self, a, R, seen):
        """What the attention gets, and how its results matter"""
        self.a, l = a, a.l; x, r = R.load(f'x-{l}')[0]; x = x.float() * r[:, None]; g, s = R.load(f'g-{l}')[0]; G = g.float() * s[:, :, None]; del g; texts = Texts(np.diff(R.first)); G1 = between(a, x + texts.attend(a, x), G, F16); del G; S = len(G1); learn, start = R.t_learn, R.t_start; t = learn & ~start; n = R.answers[0]
        self.zero, self.by = zip(*(torch.from_numpy(seen[f'{k}{l}']).to(dev) for k in 'ao')); need = torch.zeros(sum(SPLIT), device=dev); harm = torch.zeros(len(x), device=dev); self.need2 = sum(z[t].square().sum(0) for z in G1) / S / n; w2 = sum(z.square().sum(1) for z in G1) / S; self.M2, self.S2 = torch.zeros(HE * HD, HE * HD, device=dev), torch.zeros(HE * HD, HE * HD, device=dev); m2 = w2[t].mean(); w2 = w2 / m2; some = []
        for at, real in texts.group:
            y = unit(x[at]) * a.n1
            with torch.enable_grad(): Y = torch.cat([y @ a.W[k] + a.b[k] for k in 'qkv'], -1).requires_grad_(); z = heads(a, *Y.split(SPLIT, -1)); out = z @ a.W['o']; gs = [torch.autograd.grad(out, Y, G1[i][at] * real[..., None], retain_graph=i + 1 < S)[0] for i in range(S)]
            z = (z.detach()[real] - self.zero[1]) / self.by[1]; rows = at[real]; u = t[rows]
            for h in gs: h = h[real]; need += h[u].square().sum(0); harm[rows] += h.square().sum(1)
            self.M2 += gram(z[u], self.power(w2[rows][u], w2[t])); u = learn[rows] & start[rows]; self.S2 += gram(z[u], w2[rows][u])
        self.R, self.texts, self.x, self.G1 = R, texts, x, list(G1) if __name__ == '__main__' else None
        self.need1 = need / S / n; harm = harm / harm[t].mean(); X = (unit(x) * a.n1 - self.zero[0]) / self.by[0]; one = int(t.sum()); parts = lambda m: m.nonzero()[:, 0].split(30000); self.M1 = sum(gram(X[i], self.power(harm[i], harm[t])) for i in parts(t)) / one; self.S1 = sum(gram(X[i], harm[i]) for i in parts(learn & start)) / one; self.M2 /= one; self.S2 /= one
    def power(self, w, all_, lam=.5): return (w + 1e-2)**lam / ((all_ + 1e-2)**lam).mean()  # one in the mean
    def light(self, sg, o1=.03, lam=.5):
        """Numbers, kinds and steps of both matrices. a.W gets what they mean. sg: SIGMA in millionths"""
        a, out, sg = self.a, [], sg * 1e-6
        for W, M, S, need, by, place in ((torch.cat([a.W[k] for k in 'qkv'], 1), self.M1, self.S1, self.need1, self.by[0], PLACE), (a.W['o'], self.M2, self.S2, self.need2, self.by[1], None)):
            M = M.double(); M.diagonal().add_(o1 * M.diagonal().mean()); M += S.double(); L = torch.linalg.cholesky(M.flip(0, 1)); U = torch.linalg.solve_triangular(L, torch.eye(len(M), dtype=torch.double, device=dev), upper=False).flip(0, 1).float()
            W = W * by[:, None]; W, need = (W[:, place], need[place]) if place is not None else (W, need); size = W.square().mean(0).sqrt(); need = need.clamp(min=float(need.median()) * 1e-3); c = torch.maximum(torch.minimum(sg * need.rsqrt() * gmean(U.diagonal()), .7 * size), W.abs().amax(0) / 3900); q, kind = trellis(W, U, c, lam); V = q.float() * (c / 4); E_ = torch.linalg.solve_triangular(U.T, V - W, upper=False); harm = float((E_.square().sum(0) * need).sum()) * .5e6; out.append(dict(q=q, kind=kind, c=c, size=W.norm(dim=0), harm=harm, bits=float(((kind & 15).float() - 1).clamp(min=0).mean()) + 1 / 16, rel=float((V - W).norm() / W.norm())))
            back = torch.empty_like(V); back[:, place if place is not None else slice(None)] = V; back /= by[:, None]
            # The engine takes the mean off the inputs first, and what the exact matrix makes of it is a part of the bias.
            for k, w in zip('qkv', back.split(SPLIT, 1)) if place is not None else [('o', back)]: a.b[k] = a.b[k] + (self.zero[0 if place is not None else 1] @ (a.W[k] - w)); a.W[k] = w.contiguous()
        return out
def megabytes(x): return x['bits'] * x['q'].numel() / 8e6
if __name__ == '__main__':
    R = Rows(); f = Files(); seen = dict(np.load(HERE + '/inputs.npz'))
    for l in [int(x) for x in sys.argv[1].split(',')]:
        a = Layer(f, l); d = Dense(a, R, seen); W, b = dict(a.W), dict(a.b); want = d.texts.attend(a, d.x); t = R.t_test; log(f'layer {l}: statistics, {free():.1f} GB free')
        for sg in [float(x) for x in sys.argv[2].split(',')]:
            a.W, a.b = dict(W), dict(b); z = d.light(sg); off = d.texts.attend(a, d.x) - want; v = sum((g * off).sum(1).square() for g in d.G1) / len(d.G1) * .5e6; one = lambda m, k: float(v[m].sum()) / R.answers[k]
            log(f'{l:2d} SIGMA {sg}:', ', '.join(f'{y["bits"]:.3f} bits, harm {y["harm"]:.0f}, relative error {y["rel"]:.4f}' for y in z), f'{sum(map(megabytes, z)):.2f} MB; harm in the test texts {one(t & ~R.t_start, 1):.0f} and {one(t & R.t_start, 1):.0f} at the start, in the others {one(R.t_learn & ~R.t_start, 0):.0f} and {one(R.t_learn & R.t_start, 0):.0f}')
        del a, d, want, off, v; torch.cuda.empty_cache()
