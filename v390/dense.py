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
    def __init__(self, a, R, seen, most=20000):
        """What the attention gets, and how its results matter. Whole texts go together, most rows at once"""
        self.a, l = a, a.l; (x, r), (g, s) = R.load(f'x-{l}')[0], R.load(f'g-{l}')[0]; S, first = len(g), R.first[R.first <= len(x)]; learn, start = R.t_learn, R.t_start; t, n = learn & ~start, R.answers[0]; self.zero, self.by = zip(*(torch.from_numpy(seen[f'{k}{l}']).to(dev) for k in 'ao')); new = lambda *k: torch.zeros(k, device=dev); parts, lo = [], 0
        for i in range(1, len(first)):
            if i + 1 == len(first) or first[i + 1] - first[lo] > most: parts.append((int(first[lo]), int(first[i]), Texts(np.diff(first[lo:i + 1])))); lo = i
        need, need2, harm, w2 = new(sum(SPLIT)), new(D), new(R.n), new(R.n); state = lambda lo, hi: x[lo:hi].float() * r[lo:hi, None]
        for lo, hi, texts in parts:
            y0 = state(lo, hi); G = between(a, y0 + texts.attend(a, y0), g[:, lo:hi].float() * s[:, lo:hi, None], F16); need2 += sum(z[t[lo:hi]].square().sum(0) for z in G); w2[lo:hi] = sum(z.square().sum(1) for z in G) / S
            for at, real in texts.group:
                y = unit(y0[at]) * a.n1; rows = at[real] + lo
                with torch.enable_grad(): Y = torch.cat([y @ a.W[k] + a.b[k] for k in 'qkv'], -1).requires_grad_(); out = heads(a, *Y.split(SPLIT, -1)) @ a.W['o']; gs = [torch.autograd.grad(out, Y, G[i][at] * real[..., None], retain_graph=i + 1 < S)[0] for i in range(S)]
                for h in gs: h = h[real]; need += h[t[rows]].square().sum(0); harm[rows] += h.square().sum(1)
                del Y, out, gs, h
        self.need1, self.need2 = need / S / n, need2 / S / n; harm, w2 = harm / harm[t].mean(), w2 / w2[t].mean(); p1, p2 = self.power(harm, harm[t]), self.power(w2, w2[t]); self.M1, self.S1, self.M2, self.S2 = new(D, D), new(D, D), new(HE * HD, HE * HD), new(HE * HD, HE * HD); begin = learn & start
        for lo, hi, texts in parts:
            y0 = unit(state(lo, hi)) * a.n1; X = (y0 - self.zero[0]) / self.by[0]; u, v = t[lo:hi], begin[lo:hi]; self.M1 += gram(X[u], p1[lo:hi][u]); self.S1 += gram(X[v], harm[lo:hi][v])
            for at, real in texts.group: y = y0[at]; z = (heads(a, *(y @ a.W[k] + a.b[k] for k in 'qkv'))[real] - self.zero[1]) / self.by[1]; rows = at[real] + lo; u, v = t[rows], begin[rows]; self.M2 += gram(z[u], p2[rows][u]); self.S2 += gram(z[v], w2[rows][v])
        one = int(t.sum())
        for m in (self.M1, self.S1, self.M2, self.S2): m /= one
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
    R = Rows(); f = Files(); seen = dict(np.load(HERE + '/inputs.npz')); lens = np.diff(R.first); T = Texts(lens[::8]); st = R.t_start[R.t_test]
    for l in [int(x) for x in sys.argv[1].split(',')]:
        a = Layer(f, l); (x, r), (g, s) = R.load(f'x-{l}')[0], R.load(f'g-{l}')[0]; x, G = x[R.t_test].float() * r[R.t_test, None], g[:, R.t_test].float() * s[:, R.t_test, None]; del g; want = T.attend(a, x); G = between(a, x + want, G, F16); torch.cuda.reset_peak_memory_stats(); d = Dense(a, R, seen); W, b = dict(a.W), dict(a.b); log(f'layer {l}: statistics, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
        for sg in [float(x) for x in sys.argv[2].split(',')]:
            a.W, a.b = dict(W), dict(b); z = d.light(sg); off = T.attend(a, x) - want; v = sum((g * off).sum(1).square() for g in G) / len(G) * .5e6 / R.answers[1]
            log(f'{l:2d} SIGMA {sg}:', ', '.join(f'{y["bits"]:.3f} bits, harm {y["harm"]:.0f}, relative error {y["rel"]:.4f}' for y in z), f'{sum(map(megabytes, z)):.2f} MB; harm in the test texts {float(v[~st].sum()):.0f} and {float(v[st].sum()):.0f} at the start')
