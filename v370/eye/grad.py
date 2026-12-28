"""Which outputs of the matrices matter how much for the vectors? Goes back through the encoder with random directions."""
import os
import sys, time, warnings, numpy as np, math; warnings.filterwarnings('ignore'); np.seterr(all='ignore')
sys.path.insert(0, os.environ['S'] + '/t/eye/work'); import vit, look
from vit import T, tensor
D, HD, U = 1152, 16, 72
def start(rgb, **how):  # patches with their places, cos, sin
    x = vit.fit(rgb, **how); H, W, _ = x.shape; r, c = H // 16, W // 16; x = x.reshape(r // 2, 2, 16, c // 2, 2, 16, 3).transpose(0, 3, 1, 4, 6, 2, 5).reshape(r * c, 768)
    k = T('patch_embed.proj.weight'); k = (k[:, :, 0] + k[:, :, 1]).reshape(1152, 768); x = x @ k.T + T('patch_embed.proj.bias')
    rows = np.arange(r)[:, None].repeat(c, 1); cols = np.arange(c)[None].repeat(r, 0); order = lambda a: a.reshape(r // 2, 2, c // 2, 2).transpose(0, 2, 1, 3).reshape(-1); rows, cols = order(rows), order(cols); table = T('pos_embed.weight').reshape(48, 48, 1152)
    def taps(i, n): s = i * (47 / (n - 1) if n > 1 else 0); f = np.floor(s).astype(int); return np.minimum(f, 47), np.minimum(f + 1, 47), (s - f).astype(np.float32)[:, None]
    a0, a1, af = taps(rows, r); b0, b1, bf = taps(cols, c); x = x + (1 - af) * ((1 - bf) * table[a0, b0] + bf * table[a0, b1]) + af * ((1 - bf) * table[a1, b0] + bf * table[a1, b1])
    f = 10000. ** (-np.arange(18) / 18); g = np.concatenate([rows[:, None] * f, cols[:, None] * f], 1); g = np.concatenate([g, g], 1); return x.astype('f4'), np.cos(g).astype('f4'), np.sin(g).astype('f4'), r, c
def heads(y): return y.reshape(-1, HD, U).transpose(1, 0, 2)
def joined(y): return y.transpose(1, 0, 2).reshape(-1, D)
def turn(q, cs, sn): return q * cs + np.concatenate([-q[..., 36:], q[..., :36]], -1) * sn
def unturn(g, cs, sn): h = g * sn; return g * cs + np.concatenate([h[..., 36:], -h[..., :36]], -1)
def norm(x): m = x.mean(-1, keepdims=True); s = 1 / np.sqrt(((x - m) ** 2).mean(-1, keepdims=True) + 1e-6); return (x - m) * s, s
def unnorm(g, n, s): return (g - g.mean(-1, keepdims=True) - n * (g * n).mean(-1, keepdims=True)) * s
C1 = math.sqrt(2 / math.pi)
def slope(x): u = C1 * (x + .044715 * x ** 3); t = np.tanh(u); return .5 * (1 + t) + .5 * x * (1 - t * t) * C1 * (1 + .134145 * x * x)
def slope_exact(x): return np.gradient(vit.gelu(np.linspace(-8, 8, 16001, dtype='f4')), .001)[np.clip(np.rint((x + 8) * 1000), 0, 16000).astype(int)].astype('f4')
class Layer:
    """One layer, forward with what the way back needs."""
    def __init__(s, l, w=None): b = f'blocks.{l}.'; s.g = lambda k: T(b + k); s.w = w or {k: T(b + k + '.weight').T for k in ('attn.qkv', 'attn.proj', 'mlp.linear_fc1', 'mlp.linear_fc2')}
    def go(s, x, cs, sn, keep=None):
        g, w = s.g, s.w; n1, s1 = norm(x); y1 = n1 * g('norm1.weight') + g('norm1.bias'); y = y1 @ w['attn.qkv'] + g('attn.qkv.bias'); q, k, v = (heads(y[:, j * D:(j + 1) * D]) for j in range(3)); q, k = turn(q, cs, sn), turn(k, cs, sn)
        a = q @ k.transpose(0, 2, 1) / math.sqrt(U); a -= a.max(-1, keepdims=True); np.exp(a, a); a /= a.sum(-1, keepdims=True); h = joined(a @ v); x = x + h @ w['attn.proj'] + g('attn.proj.bias')
        n2, s2 = norm(x); y2 = n2 * g('norm2.weight') + g('norm2.bias'); z = y2 @ w['mlp.linear_fc1'] + g('mlp.linear_fc1.bias'); u = vit.gelu_tanh(z); x = x + u @ w['mlp.linear_fc2'] + g('mlp.linear_fc2.bias')
        if keep is not None: keep.update(n1=n1, s1=s1, y1=y1, q=q, k=k, v=v, h=h, n2=n2, s2=s2, y2=y2, z=z, u=u)
        return x
    def back(s, G, K, cs, sn, note):
        g, w = s.g, s.w; note('mlp.linear_fc2', K['u'], G); gz = G @ w['mlp.linear_fc2'].T * slope(K['z']); note('mlp.linear_fc1', K['y2'], gz); G = G + unnorm(gz @ w['mlp.linear_fc1'].T * g('norm2.weight'), K['n2'], K['s2'])
        note('attn.proj', K['h'], G); gh = heads(G @ w['attn.proj'].T); q, k, v = K['q'], K['k'], K['v']; a = q @ k.transpose(0, 2, 1) / math.sqrt(U); a -= a.max(-1, keepdims=True); np.exp(a, a); a /= a.sum(-1, keepdims=True)
        gv = a.transpose(0, 2, 1) @ gh; ga = gh @ v.transpose(0, 2, 1); ga -= (a * ga).sum(-1, keepdims=True); ga *= a; ga /= math.sqrt(U); gq = unturn(ga @ k, cs, sn); gk = unturn(ga.transpose(0, 2, 1) @ q, cs, sn)
        gy = np.concatenate([joined(gq), joined(gk), joined(gv)], 1); note('attn.qkv', K['y1'], gy); return G + unnorm(gy @ w['attn.qkv'].T * g('norm1.weight'), K['n1'], K['s1'])
def merge(x, keep=None):
    n, s = norm(x); y = (n * T('merger.norm.weight') + T('merger.norm.bias')).reshape(-1, 4608); z = y @ T('merger.linear_fc1.weight').T + T('merger.linear_fc1.bias'); u = vit.gelu(z); v = u @ T('merger.linear_fc2.weight').T + T('merger.linear_fc2.bias')
    if keep is not None: keep.update(n=n, s=s, y=y, z=z, u=u)
    return v
def pictures():
    X = os.environ['S'] + '/t/eye/'; return [(X + f'text/{n}.png', a) for n, a in (('lesson', 160), ('log', 120), ('menu', 200), ('letter', 256))] + [(X + f'pics/{n}.png', a) for n, a in (('violin', 196), ('penguin', 256), ('fortune_cookie', 144), ('chart', 256), ('molecule', 196), ('receipt', 256))]
if __name__ == '__main__':
    rng = np.random.default_rng(1); sums = {}; t0 = time.time()
    for path, area in pictures():
        x, cs, sn, r, c = start(look.bmp(path), most=area * 1024, least=area * 1024); K = [dict() for _ in range(27)]
        for l in range(27): x = Layer(l).go(x, cs, sn, K[l])
        M = {}; v = merge(x, M); G = rng.standard_normal(v.shape).astype('f4') / np.sqrt((v ** 2).mean()) / math.sqrt(v.size)
        def note(name, X, Y): s = sums.setdefault(name, [np.zeros(X.shape[1]), np.zeros(Y.shape[1]), 0]); s[0] += (X.astype('f8') ** 2).mean(0); s[1] += (Y.astype('f8') ** 2).sum(0); s[2] += 1
        note('merger.linear_fc2', M['u'], G); gz = G @ T('merger.linear_fc2.weight') * slope_exact(M['z']); note('merger.linear_fc1', M['y'], gz); G = unnorm((gz @ T('merger.linear_fc1.weight')).reshape(-1, D) * T('merger.norm.weight'), M['n'], M['s'])
        for l in range(26, -1, -1): G = Layer(l).back(G, K[l], cs, sn, lambda k, X, Y: note(f'blocks.{l}.{k}', X, Y)); K[l] = None
        print(path.split('/')[-1], r, c, f'{time.time() - t0:.0f} s', flush=True)
    np.savez(os.environ['S'] + '/t/eye/work/sens.npz', **{k + '|in': np.sqrt(s[0] / s[2]) for k, s in sums.items()}, **{k + '|out': np.sqrt(s[1] / s[2]) for k, s in sums.items()})
