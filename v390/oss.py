"""gpt-oss-20b as it was published, on one graphics card with 16 GB: one layer after the other for all texts at once, forwards and backwards; and what
rounds its experts. Matrices are [inputs, outputs]; the first matrix of an expert has 16 gates and 16 of what they multiply in turn, as in the engine."""
import ctypes, glob, json, math, os, struct, subprocess, sys, time
os.environ.setdefault('PYTORCH_CUDA_ALLOC_CONF', 'expandable_segments:True'); os.environ.setdefault('PYTORCH_ALLOC_CONF', 'expandable_segments:True')
import numpy as np, torch
D = H = 2880; HD, HE, KV, E, TOP, L = 64, 64, 8, 32, 4, 24; EPS, WINDOW = 1e-5, 128; VOCAB = 201088
F32, F16 = torch.float32, torch.float16; dev = torch.device('cuda'); HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get('WORK', '/content/w'); MODEL = os.environ.get('MODEL', '/content/m')
torch.set_grad_enabled(False); t0 = time.time(); os.makedirs(WORK, exist_ok=True)
def log(*a): print(f'{time.time() - t0:6.0f} s ', *a, flush=True)
def free(): return torch.cuda.mem_get_info()[0] / 1e9

def build():
    so, cu = WORK + '/gpu.so', HERE + '/gpu.cu'
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(cu): subprocess.run(['nvcc', '-O3', '-std=c++17', '-shared', '-Xcompiler', '-fPIC', '-o', so, cu], check=True)
    return ctypes.CDLL(so)
gpu = build(); ptr = lambda t: None if t is None else ctypes.c_void_p(t.data_ptr())

class Files:
    def __init__(self, folder=MODEL):
        self.at = {}
        for path in sorted(glob.glob(folder + '/*.safetensors')):
            b = np.memmap(path, 'u1', 'r'); n, = struct.unpack('<Q', b[:8].tobytes())
            for name, x in json.loads(b[8:8 + n].tobytes()).items():
                if name != '__metadata__': self.at[name] = b, 8 + n + x['data_offsets'][0], 8 + n + x['data_offsets'][1], x['dtype'], x['shape']
    def raw(self, name): b, lo, hi, kind, shape = self.at[name]; return torch.from_numpy(np.array(b[lo:hi])).view({'BF16': torch.bfloat16, 'U8': torch.uint8, 'F32': F32}[kind]).reshape(shape)
    def __call__(self, name, kind=F32): return self.raw(name).to(dev).to(kind)

ORDER = np.arange(H).reshape(-1, 16); ORDER = torch.from_numpy(np.stack([2 * ORDER, 2 * ORDER + 1], 1).ravel()).to(dev)  # where the columns of the first matrix are in the original
def unpack(blocks, scales):
    """[.., columns, 90, 16] and [.., columns, 90] -> [.., columns, 2880] in half precision"""
    out = torch.empty(*scales.shape, 32, dtype=F16, device=dev); assert not gpu.unpack(ptr(blocks), ptr(scales), ptr(out), ctypes.c_int64(scales.numel())); return out.view(*scales.shape[:-1], -1)

class Layer:
    def __init__(self, f, l, heads=True):
        g = lambda n, k=F32: f(f'model.layers.{l}.{n}', k); self.l = l; self.window = WINDOW if l % 2 == 0 else 1 << 30; self.n1, self.n2 = g('input_layernorm.weight'), g('post_attention_layernorm.weight')
        self.W = {x: g(f'self_attn.{x}_proj.weight').T.contiguous() for x in 'qkvo'}; self.b = {x: g(f'self_attn.{x}_proj.bias') for x in 'qkvo'}; self.sink = g('self_attn.sinks'); self.r, self.rb = g('mlp.router.weight').T.contiguous(), g('mlp.router.bias')
        p = 'mlp.experts.'; self.part = [[f.raw(f'model.layers.{l}.{p}{n}_proj_{x}').to(dev) for x in ('blocks', 'scales')] for n in ('gate_up', 'down')]; self.bias = g(p + 'gate_up_proj_bias')[:, ORDER], g(p + 'down_proj_bias'); self.light = {}
    def expert(self, e, kind=F32):
        """A [2880, 5760], its bias, B [2880, 2880], its bias"""
        if e in self.light: return self.light[e]
        A, B = (unpack(b[e], s[e]) for b, s in self.part); return A[ORDER].T.contiguous().to(kind), self.bias[0][e], B.T.contiguous().to(kind), self.bias[1][e]

def unit(x): return x * torch.rsqrt(x.square().mean(-1, keepdim=True) + EPS)
def unit_back(x, g): r = torch.rsqrt(x.square().mean(-1, keepdim=True) + EPS); u = x * r; return (g - u * ((u * g).sum(-1, keepdim=True) / x.shape[-1])) * r
def hidden(y): n = y.shape[1] // 2; y = y.view(len(y), n // 16, 2, 16); g = y[:, :, 0].clamp(max=7); return (g * torch.sigmoid(1.702 * g) * (y[:, :, 1].clamp(-7, 7) + 1)).reshape(len(y), n)
def hidden_back(y, dh):
    n = y.shape[1]; v = y.view(len(y), n // 32, 2, 16); g0, u0 = v[:, :, 0], v[:, :, 1]; g = g0.clamp(max=7); s = torch.sigmoid(1.702 * g); d = dh.view(len(y), n // 32, 16); return torch.stack([d * (s + 1.702 * g * s * (1 - s)) * (u0.clamp(-7, 7) + 1) * (g0 < 7), d * g * s * (u0.abs() < 7)], 2).reshape(len(y), n)

def speeds(theta=150000., factor=32., length=4096, fast=32., slow=1.):
    v = theta**(-np.arange(0, HD, 2) / HD); low, high = (HD * np.log(length / (x * 2 * np.pi)) / (2 * np.log(theta)) for x in (fast, slow)); low, high = max(low, 0), min(high, HD - 1); part = np.clip((np.arange(HD // 2) - low) / max(high - low, .001), 0, 1); return v * (1 - part) + v / factor * part
SPEED = torch.from_numpy(speeds()).to(dev); MORE = .1 * math.log(32) + 1
def rope(x, pos):
    """x [.., heads, 64], pos [..]"""
    a = pos[..., None].double() * SPEED; c, s = (a.cos() * MORE).to(x.dtype)[..., None, :], (a.sin() * MORE).to(x.dtype)[..., None, :]; u, v = x[..., :32], x[..., 32:]; return torch.cat([u * c - v * s, v * c + u * s], -1)

def attention(a, x): y = unit(x) * a.n1; return heads(a, *(y @ a.W[n] + a.b[n] for n in 'qkv')) @ a.W['o'] + a.b['o']  # what the attention adds to texts of the same length [texts, T, D]
def heads(a, q, k, v):
    """What the heads have found [texts, T, 4096]"""
    B, T = q.shape[:2]; pos = torch.arange(T, device=dev); q, k, v = (t.reshape(B, T, -1, HD) for t in (q, k, v)); q, k = rope(q, pos), rope(k, pos); q = q.view(B, T, KV, -1, HD).permute(0, 2, 3, 1, 4).reshape(B * KV, -1, HD)
    s = q @ k.permute(0, 2, 3, 1).reshape(B * KV, HD, T) / 8; back = pos[:, None] - pos; hide = (back < 0) | (back >= a.window); s = s.view(B, HE, T, T).masked_fill(hide, -1e30); s = torch.cat([s, a.sink.view(1, HE, 1, 1).expand(B, HE, T, 1)], 3).softmax(3)[..., :-1]
    y = s.reshape(B * KV, -1, T) @ v.permute(0, 2, 1, 3).reshape(B * KV, T, HD); return y.view(B, HE, T, HD).transpose(1, 2).reshape(B, T, -1)

class Texts:
    """Rows of several texts, one behind the other"""
    def __init__(self, lens, most=1.6e6):
        self.first = np.cumsum([0] + list(lens)); self.n = int(self.first[-1]); order = np.argsort(lens, kind='stable'); self.group = []; i = 0
        while i < len(order):
            j = i + 1
            while j < len(order) and (j + 1 - i) * int(lens[order[j]])**2 <= most: j += 1
            T = int(lens[order[j - 1]]); at = np.zeros((j - i, T), 'i8'); real = np.zeros((j - i, T), bool)
            for r, t in enumerate(order[i:j]): m = int(lens[t]); at[r, :m] = np.arange(m) + self.first[t]; real[r, :m] = True
            self.group.append((torch.from_numpy(at).to(dev), torch.from_numpy(real).to(dev))); i = j
    def attend(self, a, x):
        out = torch.empty_like(x)
        for at, real in self.group: out[at[real]] = attention(a, x[at])[real]
        return out
    def attend_back(self, a, x, G):
        """What the change G [samples, rows, D] by the result means for x"""
        out = torch.empty_like(G)
        for at, real in self.group:
            with torch.enable_grad():
                y = x[at].requires_grad_(); z = attention(a, y); m = real[..., None]
                for s in range(len(G)): out[s][at[real]] = torch.autograd.grad(z, y, G[s][at].float() * m, retain_graph=s + 1 < len(G))[0][real].to(G.dtype)
            del y, z
        return out

def choose(a, c):
    s = c @ a.r + a.rb; best = getattr(a, 'fixed', None); best = s.topk(TOP, 1).indices if best is None else best; return best, s.gather(1, best).softmax(1), s
def groups(best):
    """The rows of every expert, and their places among the four"""
    flat = best.reshape(-1); order = torch.argsort(flat, stable=True); count = torch.bincount(flat, minlength=E).tolist(); at = np.cumsum([0] + count); return [(order[at[e]:at[e + 1]] // TOP, order[at[e]:at[e + 1]] % TOP) for e in range(E)]
def mix(a, c, best, share, kind=F32, part=24000):
    out = torch.zeros(len(c), D, device=dev)
    for e, (r, k) in enumerate(groups(best)):
        if not len(r): continue
        A, ab, B, bb = a.expert(e, kind)
        for i in range(0, len(r), part): q = r[i:i + part]; out.index_add_(0, q, (hidden((c[q].to(kind) @ A).float() + ab).to(kind) @ B).float().add_(bb) * share[q, k[i:i + part]][:, None])
    return out
def forward(a, texts, x, kind=F32):
    """x [rows, D] after the layer, and what its experts got"""
    x = x + texts.attend(a, x); c = unit(x) * a.n2; best, share, _ = choose(a, c); return x + mix(a, c, best, share, kind), c, best, share
def backward(a, texts, x0, G, kind=F32, part=12000):
    """G [samples, rows, D]: the change by the state after the layer -> by x0, the one before"""
    G1 = between(a, x0 + texts.attend(a, x0), G, kind, part); return G1 + texts.attend_back(a, x0, G1)
def small(x): r = x.square().mean(1, keepdim=True).sqrt().clamp(min=1e-30) * 64; return x / r, r  # rows that a product in half precision can take, and their sizes
def between(a, x, G, kind=F32, part=12000):
    """by x, the state after the attention"""
    c = unit(x) * a.n2; best, share, _ = choose(a, c); dc = torch.zeros(len(G), len(x), D, device=dev); ds = torch.zeros(len(G), len(x), TOP, device=dev)
    for e, (r, k) in enumerate(groups(best)):
        if not len(r): continue
        A, ab, B, bb = a.expert(e, kind); At, Bt = A.T, B.T
        for i in range(0, len(r), part):
            q, w = r[i:i + part], share[r[i:i + part], k[i:i + part]][:, None]; y = (c[q].to(kind) @ A).float() + ab; h = hidden(y); z = (h.to(kind) @ B).float() + bb
            for s in range(len(G)): g = G[s, q].float(); ds[s, q, k[i:i + part]] = (g * z).sum(1); g, r1 = small(g); d, r2 = small(hidden_back(y, (g.to(kind) @ Bt).float())); dc[s].index_add_(0, q, (d.to(kind) @ At).float() * (w * r1 * r2))
    for s in range(len(G)): dr = share * (ds[s] - (share * ds[s]).sum(1, keepdim=True)); dc[s] += torch.zeros(len(x), E, device=dev).scatter_(1, best, dr) @ a.r.T; dc[s] = unit_back(x, dc[s] * a.n2)
    return dc.add_(G)

class Last:
    """The end of the model: chances of the words"""
    def __init__(self, f): self.norm = f('model.norm.weight'); self.W = f('lm_head.weight', F16)
    def scores(self, x): return ((unit(x) * self.norm).half() @ self.W.T).float()
    def start(self, x, many, seed=0, part=1500):
        """Words drawn from the shares of the model for every state, and how the logarithm of their share changes with it [many, rows, D]"""
        g = torch.Generator(dev).manual_seed(seed); out = torch.empty(many, len(x), D, device=dev)
        for i in range(0, len(x), part):
            y = x[i:i + part]; p = self.scores(y).softmax(1); w = torch.multinomial(p, many, True, generator=g); mean = ((p * 64).half() @ self.W).float() / 64
            for s in range(many): out[s, i:i + part] = unit_back(y, (self.W[w[:, s]].float() - mean) * self.norm)
        return out
    def compare(self, x, y, part=500):
        """How far the shares for y are from those for x: divergence of every row, same first word"""
        out = []
        for i in range(0, len(x), part): p, q = (self.scores(z[i:i + part]).log_softmax(1) for z in (x, y)); out.append(torch.stack([(p.exp() * (p - q)).sum(1), (p.argmax(1) == q.argmax(1)).float()]))
        return torch.cat(out, 1)

class Job(ctypes.Structure): _fields_ = [(n, ctypes.c_void_p) for n in 'T F U V iv c bit q kind err G sum'.split()] + [(n, ctypes.c_int) for n in 'units panels most zeros'.split()]
def settle(W, U, c, bit, V=None, weight=None, most=7, zeros=1):
    """W [E, k, n], U [E, k, k], V [E, n, n] or weight [E, n], steps c [E, n], what a bit may cost [E]. -> numbers, kinds [E, k / 4, n / 32], the weighted error [E]"""
    N, k, n = W.shape; P = n // 32; new = lambda *s, t=F32: torch.empty(*s, dtype=t, device=dev); q, kind = new(N, k, n, t=torch.int16), new(N, k // 4, P, t=torch.uint8); U = U.contiguous()
    def call(T, F, Ub, Vb, iv, c, panels, err, total):
        units = len(T); qq, kk, G = new(units, 64, 32, t=torch.int16), new(units, 16, t=torch.uint8), new(units, 64, 32); j = Job(*(ptr(x) for x in (T, F, Ub, Vb, iv, c, bit, qq, kk, err, G, total)), units, panels, most, zeros); assert not gpu.settle(ctypes.byref(j)); return qq, kk, G
    if V is None:
        T, iv, cc, total = W.clone(), weight.reshape(N * P, 32).contiguous(), c.reshape(N * P, 32).contiguous(), torch.zeros(N * P, device=dev)
        for s in range(0, k, 64):
            qq, kk, G = call(T[:, s:s + 64].view(N, 64, P, 32).permute(0, 2, 1, 3).reshape(-1, 64, 32), None, U[:, s:s + 64, s:s + 64].contiguous(), None, iv, cc, P, None, total); back = lambda x: x.view(N, P, 64, 32).permute(0, 2, 1, 3).reshape(N, 64, n)
            q[:, s:s + 64] = back(qq); kind[:, s // 4:s // 4 + 16] = kk.view(N, P, 16).transpose(1, 2)
            if s + 64 < k: T[:, s + 64:].baddbmm_(U[:, s:s + 64, s + 64:].transpose(1, 2), back(G), alpha=-1)
        return q, kind, total.view(N, P).sum(1)
    Err, total = new(N, n, k), torch.zeros(N, device=dev)  # Err: columns first
    for p in range(P):
        a, b = 32 * p, 32 * p + 32; T = W[:, :, a:b].contiguous(); T = T.clone() if P == 1 else T; Vb = V[:, a:b, a:b].contiguous(); iv, cc = 1 / Vb.diagonal(dim1=1, dim2=2).contiguous(), c[:, a:b].contiguous(); F = torch.stack([Err[e, :a].T @ V[e, :a, a:b] for e in range(N)]) if p else None
        for s in range(0, k, 64):
            err = new(N, 64, 32); qq, kk, G = call(T[:, s:s + 64].contiguous(), F[:, s:s + 64].contiguous() if p else None, U[:, s:s + 64, s:s + 64].contiguous(), Vb, iv, cc, 1, err, total); q[:, s:s + 64, a:b] = qq; kind[:, s // 4:s // 4 + 16, p] = kk; Err[:, a:b, s:s + 64] = err.transpose(1, 2)
            if s + 64 < k: T[:, s + 64:].baddbmm_(U[:, s:s + 64, s + 64:].transpose(1, 2), G, alpha=-1)
    return q, kind, total

def factor(m, damp, X=None, w=None, kind=torch.float64):
    """U upper, UᵀU = (m + damp of its mean diagonal + Xᵀ w X)⁻¹"""
    m = m.to(kind).clone(); m.diagonal().add_(damp * m.diagonal().mean())
    if X is not None and len(X): x = X.to(kind) * w.to(kind).sqrt()[:, None]; m += x.T @ x
    c = torch.linalg.cholesky(m.flip(0, 1)); return torch.linalg.solve_triangular(c, torch.eye(len(m), dtype=kind, device=dev), upper=False).flip(0, 1).float()
def factor_even(m, damp, kind=F32):
    """The same with a part of every entry of the diagonal"""
    d = m.diagonal().clamp(min=m.diagonal().max() * 1e-12); s = d.rsqrt(); n = m * s[:, None] * s; n.diagonal().fill_(1 + damp); c = torch.linalg.cholesky(n.to(kind).flip(0, 1)); return (torch.linalg.solve_triangular(c, torch.eye(len(m), dtype=kind, device=dev), upper=False).flip(0, 1) * s).float() * (1 + damp)**.5
def gmean(x): return x.log().mean(-1).exp()
def size(kind): b = (kind & 15).long(); return 16 * int(b.sum()) + kind.numel()  # bytes
