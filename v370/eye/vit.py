"""Qwen4's vision part in numpy, as a reference. see(rgb) -> vectors [rows*columns][2048], rows, columns"""
import os
import json, math, numpy as np
S = os.environ['S'] + '/t/eye/'
_index = json.load(open(S + 'eye.bin.json')); _raw = np.memmap(S + 'eye.bin', np.uint8, 'r')
def tensor(name):
    x = _index['model.visual.' + name]; a = np.frombuffer(_raw[x['at']:x['at'] + x['bytes']].tobytes(), np.uint16).astype(np.uint32) << 16
    return a.view(np.float32).reshape(x['shape'])
def cubic(x, a=-.5):
    x = np.abs(x); return np.where(x < 1, ((a + 2) * x - (a + 3)) * x * x + 1, np.where(x < 2, (((x - 5) * x + 8) * x - 4) * a, 0))
def weights(n, m):  # from n to m numbers, like PIL: the filter gets wider when the picture gets smaller
    s = n / m; w = max(s, 1); out = np.zeros((m, n), np.float64)
    for i in range(m):
        c = (i + .5) * s; lo = max(int(c - 2 * w + .5), 0); hi = min(int(c + 2 * w + .5), n); k = cubic((np.arange(lo, hi) + .5 - c) / w); out[i, lo:hi] = k / k.sum()
    return out
def sides(h, w, least=65536, most=1048576):
    H, W = max(32, round(h / 32) * 32), max(32, round(w / 32) * 32)
    if H * W > most: b = math.sqrt(h * w / most); H, W = max(32, math.floor(h / b / 32) * 32), max(32, math.floor(w / b / 32) * 32)
    elif H * W < least: b = math.sqrt(least / (h * w)); H, W = math.ceil(h * b / 32) * 32, math.ceil(w * b / 32) * 32
    return H, W
def fit(rgb, **how):
    h, w = rgb.shape[:2]; H, W = sides(h, w, **how); x = rgb.astype(np.float64)
    if (H, W) != (h, w):  # first the columns, then the rows, rounded to bytes in between as PIL does
        x = np.clip(np.rint(np.einsum('mn,hnc->hmc', weights(w, W), x, optimize=True)), 0, 255); x = np.clip(np.rint(np.einsum('mn,nwc->mwc', weights(h, H), x, optimize=True)), 0, 255)
    return (x / 255 * 2 - 1).astype(np.float32)
def gelu_tanh(x): return .5 * x * (1 + np.tanh(math.sqrt(2 / math.pi) * (x + .044715 * x * x * x)))
def gelu(x):
    from math import erf
    t = np.linspace(-6, 6, 24001); e = np.array([erf(v / math.sqrt(2)) for v in t]); return .5 * x * (1 + np.interp(x, t, e).astype(np.float32))
def norm(x, w, b): m = x.mean(-1, keepdims=True); return (x - m) / np.sqrt(((x - m) ** 2).mean(-1, keepdims=True) + 1e-6) * w + b
_p = {}
def T(name):
    if name not in _p: _p[name] = tensor(name)
    return _p[name]
def see(rgb, theta=10000., trace=None, **how):
    x = fit(rgb, **how); H, W, _ = x.shape; r, c = H // 16, W // 16
    x = x.reshape(r // 2, 2, 16, c // 2, 2, 16, 3).transpose(0, 3, 1, 4, 6, 2, 5).reshape(r * c, 768)
    k = T('patch_embed.proj.weight'); k = (k[:, :, 0] + k[:, :, 1]).reshape(1152, 768)
    x = x @ k.T + T('patch_embed.proj.bias')
    rows = np.arange(r)[:, None].repeat(c, 1); cols = np.arange(c)[None].repeat(r, 0)
    order = lambda a: a.reshape(r // 2, 2, c // 2, 2).transpose(0, 2, 1, 3).reshape(-1)
    rows, cols = order(rows), order(cols); table = T('pos_embed.weight').reshape(48, 48, 1152)
    def taps(i, n): s = i * (47 / (n - 1) if n > 1 else 0); f = np.floor(s).astype(int); return np.minimum(f, 47), np.minimum(f + 1, 47), (s - f).astype(np.float32)[:, None]
    a0, a1, af = taps(rows, r); b0, b1, bf = taps(cols, c)
    x = x + (1 - af) * ((1 - bf) * table[a0, b0] + bf * table[a0, b1]) + af * ((1 - bf) * table[a1, b0] + bf * table[a1, b1])
    f = theta ** (-np.arange(18) / 18); g = np.concatenate([rows[:, None] * f, cols[:, None] * f], 1); g = np.concatenate([g, g], 1); cos, sin = np.cos(g).astype(np.float32), np.sin(g).astype(np.float32)
    turn = lambda q: q * cos + np.concatenate([-q[..., 36:], q[..., :36]], -1) * sin
    for i in range(27):
        b = f'blocks.{i}.'; y = norm(x, T(b + 'norm1.weight'), T(b + 'norm1.bias')) @ T(b + 'attn.qkv.weight').T + T(b + 'attn.qkv.bias')
        q, k, v = (y[:, j * 1152:(j + 1) * 1152].reshape(-1, 16, 72).transpose(1, 0, 2) for j in range(3)); q, k = turn(q), turn(k)
        a = q @ k.transpose(0, 2, 1) / math.sqrt(72); a -= a.max(-1, keepdims=True); a = np.exp(a); a /= a.sum(-1, keepdims=True)
        x = x + (a @ v).transpose(1, 0, 2).reshape(-1, 1152) @ T(b + 'attn.proj.weight').T + T(b + 'attn.proj.bias')
        x = x + gelu_tanh(norm(x, T(b + 'norm2.weight'), T(b + 'norm2.bias')) @ T(b + 'mlp.linear_fc1.weight').T + T(b + 'mlp.linear_fc1.bias')) @ T(b + 'mlp.linear_fc2.weight').T + T(b + 'mlp.linear_fc2.bias')
        if trace is not None: trace.append(x.copy())
    x = norm(x, T('merger.norm.weight'), T('merger.norm.bias')).reshape(-1, 4608)
    x = gelu(x @ T('merger.linear_fc1.weight').T + T('merger.linear_fc1.bias')) @ T('merger.linear_fc2.weight').T + T('merger.linear_fc2.bias')
    return x.astype(np.float32), r // 2, c // 2
