"""The two predictors in numpy: DFlash (one mix of the states for all layers) and DFlare (a mix of its own for every layer)."""
import json, math, struct, numpy as np

def tensors(path):
    raw = np.memmap(path, 'u1', 'r'); n = struct.unpack('<Q', raw[:8].tobytes())[0]; h = json.loads(raw[8:8 + n].tobytes()); h.pop('__metadata__', None); out = {}
    for k, v in h.items():
        a, b = v['data_offsets']; assert v['dtype'] == 'BF16'
        x = np.frombuffer(raw[8 + n + a:8 + n + b].tobytes(), '<u2').astype('u4') << 16; out[k] = x.view('f4').reshape(v['shape'])
    return out

def yarn(base=150000., dim=64, factor=32., orig=4096, fast=32., slow=1.):
    f = 1 / base ** (np.arange(0, dim, 2) / dim); find = lambda r: dim * math.log(orig / (r * 2 * math.pi)) / (2 * math.log(base))
    lo, hi = max(find(fast), 0), min(find(slow), dim - 1); ramp = np.clip((np.arange(dim // 2) - lo) / (hi - lo), 0, 1)  # truncate: false
    return (f / factor * ramp + f * (1 - ramp)).astype('f8'), .1 * math.log(factor) + 1

rms = lambda x, w, eps=1e-5: x / np.sqrt((x * x).mean(-1, keepdims=True) + eps) * w
silu = lambda x: x / (1 + np.exp(-x))

class Draft:
    TAP = [1, 4, 6, 7, 11, 12, 15, 16, 18, 21]  # layers whose results gen.py has saved

    def __init__(self, folder):
        self.c = json.load(open(folder + '/config.json')); self.t = t = tensors(folder + '/model.safetensors'); self.flare = 'layer_fusion_weights' in t
        self.use = [self.TAP.index(i) for i in self.c['dflash_config']['target_layer_ids']]; self.mask = self.c['dflash_config']['mask_token_id']; self.L = 8
        self.inv, self.scale = yarn()
        if self.flare: w = t['layer_fusion_weights'].astype('f8'); w = np.exp(w - w.max(1, keepdims=True)); self.fuse = (w / w.sum(1, keepdims=True)).astype('f4')

    def turn(self, x, pos):  # [heads, n, 64]
        a = pos[:, None] * self.inv; c, s = np.cos(np.concatenate([a, a], 1)) * self.scale, np.sin(np.concatenate([a, a], 1)) * self.scale
        half = np.concatenate([-x[..., 32:], x[..., :32]], -1); return (x * c + half * s).astype('f4')

    def context(self, x):
        """Keys and values of all layers for the states x [n, 10, 2880] of the model."""
        t, n = self.t, len(x); x = x[:, self.use].astype('f4'); pos = np.arange(n); out = []
        if not self.flare: y = rms(x.reshape(n, -1) @ t['fc.weight'].T, t['hidden_norm.weight'])
        for l in range(self.L):
            p = f'layers.{l}.self_attn.'; a = '_target' if self.flare else ''
            if self.flare: y = rms(np.einsum('nth,t->nh', x, self.fuse[l]), t['hidden_norm.weight'])
            k = (y @ t[p + f'k_proj{a}.weight'].T + t[p + f'k_proj{a}.bias']).reshape(n, 8, 64); v = (y @ t[p + f'v_proj{a}.weight'].T + t[p + f'v_proj{a}.bias']).reshape(n, 8, 64)
            out.append((self.turn(rms(k, t[p + 'k_norm.weight']).transpose(1, 0, 2), pos), v.transpose(1, 0, 2)))
        return out

    def block(self, e, past, at, window=0):
        """e [8, 2880]: embeddings of the token at `at` and of the masks after it. past: context(); only positions below `at` are seen."""
        t = self.t; h = e; n = len(e); pos = np.arange(at, at + n); lo = max(0, at - window) if window else 0
        for l in range(self.L):
            if l in getattr(self, 'skip', []): continue
            p = f'layers.{l}.'; a = p + 'self_attn.'; x = rms(h, t[p + 'input_layernorm.weight'])
            q = self.turn(rms((x @ t[a + 'q_proj.weight'].T + t[a + 'q_proj.bias']).reshape(n, 64, 64), t[a + 'q_norm.weight']).transpose(1, 0, 2), pos)
            k = self.turn(rms((x @ t[a + 'k_proj.weight'].T + t[a + 'k_proj.bias']).reshape(n, 8, 64), t[a + 'k_norm.weight']).transpose(1, 0, 2), pos); v = (x @ t[a + 'v_proj.weight'].T + t[a + 'v_proj.bias']).reshape(n, 8, 64).transpose(1, 0, 2)
            K = np.concatenate([past[l][0][:, lo:at], k], 1); V = np.concatenate([past[l][1][:, lo:at], v], 1)
            s = q.reshape(8, 8, n, 64) @ K[:, None].transpose(0, 1, 3, 2) / 8; s = np.exp(s - s.max(-1, keepdims=True)); s /= s.sum(-1, keepdims=True)
            o = (s @ V[:, None]).reshape(64, n, 64).transpose(1, 0, 2).reshape(n, 4096); h = h + o @ t[a + 'o_proj.weight'].T + t[a + 'o_proj.bias']
            x = rms(h, t[p + 'post_attention_layernorm.weight']); h = h + (silu(x @ t[p + 'mlp.gate_proj.weight'].T) * (x @ t[p + 'mlp.up_proj.weight'].T)) @ t[p + 'mlp.down_proj.weight'].T
        return rms(h, t['norm.weight'])

    def blocks(self, e, where, window=0):
        """Many blocks at once. e [places, n, 2880]; where: [(context(), place)]. The products are shared, only the attention is done one by one."""
        t = self.t; P, n, D = e.shape; h = e.reshape(P * n, D).copy(); pos = np.concatenate([np.arange(at, at + n) for _, at in where]); f = np.matmul
        for l in range(self.L):
            if l in getattr(self, 'skip', []): continue
            p = f'layers.{l}.'; a = p + 'self_attn.'; x = rms(h, t[p + 'input_layernorm.weight'])
            q = self.turn(rms((x @ t[a + 'q_proj.weight'].T + t[a + 'q_proj.bias']).reshape(P * n, 64, 64), t[a + 'q_norm.weight']).transpose(1, 0, 2), pos)
            k = self.turn(rms((x @ t[a + 'k_proj.weight'].T + t[a + 'k_proj.bias']).reshape(P * n, 8, 64), t[a + 'k_norm.weight']).transpose(1, 0, 2), pos); v = (x @ t[a + 'v_proj.weight'].T + t[a + 'v_proj.bias']).reshape(P * n, 8, 64).transpose(1, 0, 2); o = np.empty((P * n, 4096), 'f4')
            for i, (past, at) in enumerate(where):
                see = np.r_[0:min(at, getattr(self, 'first', 0)), max(min(at, getattr(self, 'first', 0)), at - window):at] if window else slice(0, at); s = slice(i * n, i * n + n); K = np.concatenate([past[l][0][:, see], k[:, s]], 1); Q = q[:, s].reshape(8, 8 * n, 64); w = Q @ K.transpose(0, 2, 1) / 8; w = np.exp(w - w.max(-1, keepdims=True)); w /= w.sum(-1, keepdims=True)
                o[s] = (w @ np.concatenate([past[l][1][:, see], v[:, s]], 1)).reshape(64, n, 64).transpose(1, 0, 2).reshape(n, 4096)
            h += o @ t[a + 'o_proj.weight'].T + t[a + 'o_proj.bias']; x = rms(h, t[p + 'post_attention_layernorm.weight']); h += (silu(x @ t[p + 'mlp.gate_proj.weight'].T) * (x @ t[p + 'mlp.up_proj.weight'].T)) @ t[p + 'mlp.down_proj.weight'].T
        return rms(h, t['norm.weight']).reshape(P, n, D)
