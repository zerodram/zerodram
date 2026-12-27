"""The predictor of Qwen4 in plain numpy, with the original weights. guess(E, H): states [T, 2048] in the order of the original."""
import json, sys, time, numpy as np
np.seterr(all='ignore')
import warnings; warnings.filterwarnings('ignore')
P = '/private/tmp/claude-501/s/054643510231/scratchpad/t/mtp/mtp.bin'
place, raw = json.load(open(P + '.json')), np.memmap(P, 'u2', 'r')
def t(k, *at):
    q = place['mtp.' + k]; x = raw[q['at'] // 2:(q['at'] + q['bytes']) // 2].reshape(q['shape'])
    if at: x = x[at]
    return (np.asarray(x).astype('u4') << 16).view('f4')
sig = lambda x: 1 / (1 + np.exp(-x)); silu = lambda x: x * sig(x)
unit = lambda x: x / np.sqrt((x * x).mean(-1, keepdims=True) + 1e-6)
def gate(p, H, shares=True):
    """H [T, 4, D] -> the input of the block, and the shares of the branches in its result"""
    n = unit(H).reshape(len(H), -1) * (1 + t(p + 'hc_norm.weight'))
    x = silu(n @ t(p + 'input_mix_weight_down.weight').T / 4) @ t(p + 'input_mix_weight_up.weight').T
    return (n * sig(x)).reshape(H.shape).mean(1), 2 * sig(n @ t(p + 'block_inject_weight.weight').T / 4) if shares else None
def turn(x, theta=1e7, some=64):
    T = x.shape[0]; a = np.arange(T)[:, None] / theta ** (np.arange(0, some, 2) / some); c, s = np.cos(a)[:, None].astype('f4'), np.sin(a)[:, None].astype('f4')
    u, v = x[..., :some // 2], x[..., some // 2:some]
    return np.concatenate([u * c - v * s, v * c + u * s, x[..., some:]], -1)
def attention(x, reach=None):
    T, H, G, d = len(x), 16, 2, 256; p = 'layers.0.self_attn.'
    a = (x @ t(p + 'q_proj.weight').T).reshape(T, H, 2, d); q, g = a[:, :, 0], a[:, :, 1]
    k, v = ((x @ t(p + i + '_proj.weight').T).reshape(T, G, d) for i in 'kv')
    q, k = turn(unit(q) * (1 + t(p + 'q_norm.weight'))), turn(unit(k) * (1 + t(p + 'k_norm.weight')))
    far = np.arange(T)[:, None] - np.arange(T); no = (far < 0) | (far >= (reach or T)); out = np.empty((T, H, d), 'f4')
    for h in range(H):
        s = q[:, h] @ k[:, h // (H // G)].T / 16; s[no] = -np.inf; s = np.exp(s - s.max(-1, keepdims=True)); out[:, h] = s / s.sum(-1, keepdims=True) @ v[:, h // (H // G)]
    return (out * sig(g)).reshape(T, -1) @ t(p + 'o_proj.weight').T
def experts(z, top=8):
    p = 'layers.0.mlp.'; s = z @ t(p + 'gate.weight').T; i = np.argsort(-s, 1)[:, :top]; w = np.take_along_axis(s, i, 1); w = np.exp(w - w.max(1, keepdims=True)); w /= w.sum(1, keepdims=True)
    out = np.zeros_like(z)
    for e in np.unique(i):
        r, c = np.nonzero(i == e); y = z[r] @ t(p + 'experts.gate_up_proj', int(e)).T
        out[r] += (silu(y[:, :512]) * y[:, 512:]) @ t(p + 'experts.down_proj', int(e)).T * w[r, c][:, None]
    q = p + 'shared_expert'; y = silu(z @ t(q + '.gate_proj.weight').T) * (z @ t(q + '.up_proj.weight').T) @ t(q + '.down_proj.weight').T
    return out + y * sig(z @ t(q + '_gate.weight').T), i
def guess(E, H, reach=None):
    """E [T, D]: the vector of token t + 1, H [T, 4, D]: the state of token t. Returns [T, D] for the scores of token t + 2, and the new states"""
    e = unit(E) * (1 + t('pre_fc_norm_embedding.weight')) @ t('fc_embedding.weight').T
    h = (unit(H.reshape(len(H), -1)) * (1 + t('pre_fc_norm_hidden.weight'))).reshape(H.shape) @ t('fc_hidden.weight').T + e[:, None]
    p = 'layers.0.'; x, w = gate(p + 'attn_hyper_connection.', h); h = h + attention(x, reach)[:, None] * w[..., None]
    z, w = gate(p + 'mlp_hyper_connection.', h); o, i = experts(z); h = h + o[:, None] * w[..., None]
    return gate('hyper_connection_mixer.', h, False)[0], h
