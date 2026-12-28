"""again.py LAYERS EXPERTS SIGMA SWEEPS ... [name=value]: what it brings to look at every block again when all the others are known. settle() goes once through a matrix and
can only make up for what lies behind it; here every block of 64 inputs x 32 columns is chosen anew (numbers and kinds) for the errors of all others, and kept if it is better."""
import light
from light import *
once = light.settle; SWEEPS = 0; TELL = []
def moments(U): x = torch.linalg.solve_triangular(U, torch.eye(U.shape[-1], device=dev), upper=True); return x @ x.T  # (UᵀU)⁻¹
def factors(M, k):
    """For the blocks along the diagonal: U upper, UᵀU = block⁻¹"""
    b = torch.stack([M[:, i:i + k, i:i + k] for i in range(0, M.shape[1], k)], 1).double(); c = torch.linalg.cholesky(b.flip(-1, -2)); return torch.linalg.solve_triangular(c, torch.eye(k, dtype=b.dtype, device=dev).expand_as(c), upper=False).flip(-1, -2).float()
def cost(kind): b = (kind & 15).float(); return (128 * b + 8).sum(-1)
def again(W, U, V, c, bit, q, kind, sweeps, most, zeros):
    N, k, n = W.shape; M, O = torch.stack([moments(u) for u in U]), torch.stack([moments(v) for v in V]); Ub, Vb = factors(M, 64), factors(O, 32); Mi, Oi = Ub.transpose(2, 3) @ Ub, Vb.transpose(2, 3) @ Vb
    cq = q * c[:, None]; X = (W - cq) @ O; J = lambda: torch.stack([((W[e] - cq[e]) * (M[e] @ X[e])).sum() for e in range(N)]); start = J(); size0 = cost(kind.transpose(1, 2).reshape(N, -1)); changed = []
    for s in range(sweeps):
        many = torch.zeros((), device=dev)
        for p in range(n // 32):
            a, b = 32 * p, 32 * p + 32; cc, vb = c[:, a:b].contiguous(), Vb[:, p].contiguous(); iv = 1 / vb.diagonal(dim1=1, dim2=2).contiguous()
            for i in range(k // 64):
                r = slice(64 * i, 64 * i + 64); g = M[:, r] @ X[:, :, a:b]; old = cq[:, r, a:b]; T = (old + Mi[:, i] @ g @ Oi[:, p]).contiguous(); ub = Ub[:, i].contiguous(); total = torch.zeros(N, device=dev)
                qq, kk, G = torch.empty(N, 64, 32, dtype=torch.int16, device=dev), torch.empty(N, 16, dtype=torch.uint8, device=dev), torch.empty(N, 64, 32, device=dev)
                j = Job(*(ptr(x) for x in (T, None, ub, vb, iv, cc, bit, qq, kk, None, G, total)), N, 1, most, zeros); assert not gpu.settle(ctypes.byref(j)); was = kind[:, 16 * i:16 * i + 16, p]
                ok = total + bit * cost(kk) < (ub @ g @ vb.transpose(1, 2)).square().sum((1, 2)) + bit * cost(was); many += ok.sum(); new = torch.where(ok[:, None, None], qq * cc[:, None], old); X[:, r] -= (new - old) @ O[:, a:b]
                cq[:, r, a:b] = new; q[:, r, a:b] = torch.where(ok[:, None, None], qq, q[:, r, a:b]); kind[:, 16 * i:16 * i + 16, p] = torch.where(ok[:, None], kk, was)
        changed.append(float(many) / N / (n // 32) / (k // 64))
    end = J(); TELL.append((float((end / start).log2().mean()) / 2, float((cost(kind.transpose(1, 2).reshape(N, -1)) - size0).mean()) / k / n, changed)); return q, kind, end
def twice(W, U, c, bit, V=None, weight=None, most=7, zeros=1):
    q, kind, total = once(W, U, c, bit, V, weight, most, zeros); return (q, kind, total) if not SWEEPS or V is None else again(W, U, V, c, bit, q, kind, SWEEPS, most, zeros)
light.settle = twice
if __name__ == '__main__':
    layers, es = [int(x) for x in sys.argv[1].split(',')], [int(x) for x in sys.argv[2].split(',')]; sg = float(sys.argv[3]); o = options(['batch=8'] + [w for w in sys.argv[4:] if '=' in w]); R = Rows(os.environ.get('MORE')); f = Files(); every = {}
    for l in layers:
        b = Bench(Layer(f, l), R); log(f'layer {l}: {free():.1f} GB free')
        for spec in [w for w in sys.argv[4:] if '=' not in w]:
            SWEEPS, sigma = int(spec.split('@')[0]), float(spec.split('@')[1]) if '@' in spec else sg; TELL.clear(); t = time.time(); res = []
            for i in range(0, len(es), o['batch']):
                for x in b.light(es[i:i + o['batch']], sigma, o): x |= b.judge(x); res.append({k: x[k] for k in ('ka', 'kb', 'harm', 'use', 'row', 'text', 'start', 'rel', 'guess')})
            every.setdefault(spec, []).extend(res); torch.cuda.synchronize(); log(f'{l:2d} {spec} sweeps at {sigma}:', summary(res), f'{time.time() - t:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB', '; '.join(f'error {x[0]:+.3f} bits, size {x[1]:+.3f}, new {" ".join(f"{y:.2f}" for y in x[2])}' for x in TELL))
    for spec, res in every.items(): log(f'together {spec}', summary(res))
