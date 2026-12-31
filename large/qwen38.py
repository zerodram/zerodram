"""Compresses Qwen3.8-27B, a model with 27 billion weights and no experts, on a small graphics card: 15 GB of its memory, 30 GB of main memory and
60 GB of disk are enough. The original, 56 GB, is read from the internet layer by layer and not kept (ORIGINAL=FOLDER keeps it, see glimmer.py).

    qwen38.py statistics MODEL --data TEXTS.npz --statistics FILE.pt     how strongly the answers react to every output of every matrix
    qwen38.py measure MODEL --data TEXTS.npz --statistics FILE.pt --out BETTER.pt     and what really happens if a part of the model is rounded
    qwen38.py run MODEL --data TEXTS.npz --statistics BETTER.pt --parts FOLDER --size 9.6
    qwen38.py join MODEL --parts FOLDER --out FILE.zdram

A run that was interrupted goes on from the last layers that it has kept in FOLDER, see --every, if it is started again. MODEL: a folder with the files
of the original, or their place on huggingface.co. TEXTS: see qwen38_texts.py.

The method is that of glimmer.py: every matrix is fitted to the states that the rounded layers before it give, towards those of the original, and
rounded with steps that follow the harm that an error does to the answers. What is different:
* Three of four layers have a recurrence instead of an attention, as in qwen4.py. Its gate is a SiLU here, and its numbers are kept in single precision.
* The residual stream has no norms behind the blocks, so every token counts the same in the fits.
* Every row of the samples counts the same in the statistics, however many of its tokens the model wrote: so a kind of text counts as much as it has
  rows. Most of them are thoughts and answers of the model itself.
* The file is of kind 4 and format 13 (docs/format.md): one state, the dense part as ordinary matrices, an attention that sees the whole text."""
import argparse
import copy
import math
import os
import pickle
import time
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault('PYTORCH_CUDA_ALLOC_CONF', 'expandable_segments:True')
os.environ.setdefault('PYTORCH_ALLOC_CONF', 'expandable_segments:True')
import numpy as np
import torch
import torch.nn.functional as F

from compress import chunks, dev, fisher, gated, level, log, nest, pairs, spread
from glimmer import HALF, Moments, Parts, Rate, Rounded, Source, Words, coarse, fit, power, scaled, times

torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction = False
P = 'model.language_model.'
HEAD, WORDS, NORM = 'lm_head.weight', P + 'embed_tokens.weight', P + 'norm.weight'
UNIT, BLOCK, PART, ASKS = 128, 64, 4096, 1  # dimensions of the heads of a recurrence; tokens of a block of it; rows at a time; heads of the index


def up(n):
    return (n + 31) // 32 * 32


# ---------------------------------------------------------------------------------------------------------------------------------- weights
class Layer:
    """Matrices are [inputs, outputs], in half precision. A of a recurrence: queries, keys and values, gates, steps, decays. A of an attention: queries,
    keys, values, gates, and a key of the index that the engine has for Qwen4, which is 0 here. M: 16 gates of hidden units, 16 of what they multiply, and
    so on. D: what follows them. O: what follows the heads."""

    def __init__(self, source, net, i):
        p = f'{P}layers.{i}.'
        t = lambda k: source(p + k + '.weight')
        self.linear = net.kinds[i] == 'linear_attention'
        if self.linear:
            q = p + 'linear_attn.'
            self.raw = {k: source(f'{q}in_proj_{k}.weight') for k in ('qkv', 'z', 'b', 'a')} | dict(o=source(q + 'out_proj.weight'))
            self.conv = source(q + 'conv1d.weight').float()
            self.rate, self.bias = -source(q + 'A_log').float().exp(), source(q + 'dt_bias').float()
            self.gnorm = source(q + 'norm.weight').float()
        else:
            q = 'self_attn.'
            self.raw = {k: t(q + k + '_proj') for k in 'qkvo'}
            self.qn, self.kn = (1 + t(q + x + '_norm').float() for x in 'qk')
        self.raw.update(g=t('mlp.gate_proj'), u=t('mlp.up_proj'), d=t('mlp.down_proj'))
        self.n1, self.n2 = (1 + t(k).float() for k in ('input_layernorm', 'post_attention_layernorm'))

    def cuda(self, net):
        take = lambda k: self.raw.pop(k).to(dev).to(HALF)
        if self.linear:
            pad = lambda x: F.pad(x, (0, 0, 0, up(len(x)) - len(x)))
            self.A = torch.cat([take('qkv'), take('z'), pad(take('b')), pad(take('a'))]).T.contiguous()
            self.shift = torch.zeros(self.A.shape[1], device=dev)
            self.shift[-up(net.VH):][:net.VH] = self.bias.to(dev)
            self.conv, self.rate, self.gnorm = self.conv.to(dev), self.rate.to(dev), self.gnorm.to(dev)
        else:
            a = take('q').unflatten(0, (net.H, 2, net.HD))
            k, v = take('k').unflatten(0, (net.G, net.HD)), take('v')
            index = torch.zeros((ASKS + 1) * UNIT, net.D, dtype=HALF, device=dev)
            self.A = torch.cat([a[:, 0][:, net.turned].flatten(0, 1), k[:, net.turned].flatten(0, 1), v, a[:, 1].flatten(0, 1), index]).T.contiguous()
            self.shift = torch.zeros(self.A.shape[1], device=dev)
            self.qn, self.kn = self.qn.to(dev)[net.turned], self.kn.to(dev)[net.turned]
        self.O = take('o').T.contiguous()
        M = torch.cat([take('g'), take('u')])
        self.M = M[pairs(torch.arange(len(M) // 2, device=dev))].T.contiguous()
        del M
        self.D = take('d').T.contiguous()
        self.n1, self.n2 = self.n1.to(dev), self.n2.to(dev)
        return self

    def reorder(self, resid, hidden):
        """New numbers for the dimensions of the residual stream [D] and of the hidden units [F]."""
        self.A, self.O = self.A[resid], self.O[:, resid]
        back = pairs(torch.arange(len(hidden), device=dev)).argsort()  # where a column is now
        self.M, self.D = self.M[resid][:, back[pairs(hidden)]], self.D[hidden][:, resid]
        self.n1, self.n2 = self.n1[resid], self.n2[resid]


def load(source, net, order):
    """Layers in some order. The next one is read ahead."""
    order = list(order)
    with ThreadPoolExecutor(1) as pool:
        wait = pool.submit(Layer, source, net, order[0])
        for k, i in enumerate(order):
            layer = wait.result()
            wait = pool.submit(Layer, source, net, order[k + 1]) if k + 1 < len(order) else None
            yield i, layer.cuda(net)
            del layer


# -------------------------------------------------------------------------------------------------------------------------------------- net
class Qwen:
    def __init__(self, source, T):
        c = source.config.get('text_config', source.config)
        self.c, self.T, self.D, self.count, self.eps = c, T, c['hidden_size'], c['num_hidden_layers'], c['rms_norm_eps']
        self.H, self.G, self.HD, self.F = c['num_attention_heads'], c['num_key_value_heads'], c['head_dim'], c['intermediate_size']
        self.KH, self.VH, self.kinds = c['linear_num_key_heads'], c['linear_num_value_heads'], c['layer_types']
        rope = c['rope_parameters']
        self.some, self.theta = int(self.HD * rope['partial_rotary_factor']), rope['rope_theta']
        assert UNIT == c['linear_key_head_dim'] == c['linear_value_head_dim'] and self.some == 64 and c['linear_conv_kernel_dim'] == 4
        assert rope.get('rope_type', 'default') == 'default' and c['hidden_act'] == 'silu' and c.get('attn_output_gate', True)
        assert not c['attention_bias'] and not c['tie_word_embeddings'] and c.get('output_gate_type', 'swish') == 'swish'
        assert self.VH % self.KH == 0 and self.H % self.G == 0
        x = torch.arange(self.some // 2, device=dev).view(-1, 16)
        self.turned = torch.cat([torch.cat([x, x + self.some // 2], 1).flatten(), torch.arange(self.some, self.HD, device=dev)])
        turn = torch.arange(T, device=dev)[:, None] / self.theta**(torch.arange(0, self.some, 2, device=dev) / self.some)
        self.cos, self.sin = turn.cos().view(T, 1, -1, 16), turn.sin().view(T, 1, -1, 16)
        self.speed = (1 / self.theta**(np.arange(0, self.some, 2) / self.some)).astype('f')

    def unit(self, x):
        return x * torch.rsqrt(x.square().mean(-1, keepdim=True) + self.eps)

    def turn(self, x):
        """x [texts, T, heads, dimensions]: the first 64 numbers turn with the position."""
        u, v = x[..., :self.some].unflatten(-1, (-1, 2, 16)).unbind(-2)
        y = torch.stack([u * self.cos - v * self.sin, v * self.cos + u * self.sin], -2).flatten(-3)
        return torch.cat([y, x[..., self.some:]], -1)

    def attention(self, y, L):
        """y [rows, columns of A]: what the heads give."""
        a = y[:, :(2 * self.H + 2 * self.G) * self.HD].view(-1, self.T, 2 * self.H + 2 * self.G, self.HD)
        q, k, v, g = a.split([self.H, self.G, self.G, self.H], 2)
        q, k = self.turn(self.unit(q) * L.qn).transpose(1, 2), self.turn(self.unit(k) * L.kn).transpose(1, 2)
        s, out = self.H // self.G, []
        for t in chunks(len(q), 2):  # the scores of two texts at a time
            out.append(F.scaled_dot_product_attention(q[t], k[t].repeat_interleave(s, 1), v[t].transpose(1, 2).repeat_interleave(s, 1), is_causal=True))
        return (torch.cat(out).transpose(1, 2) * g.sigmoid()).flatten(2).flatten(0, 1)

    def recurrence(self, y, L):
        """The same for a layer with a recurrence, in blocks of 64 tokens."""
        T, KH, VH = self.T, self.KH, self.VH
        y = y.view(-1, T, y.shape[1])
        C, W, s, n = (2 * KH + VH) * UNIT, VH * UNIT, VH // KH, len(y)
        u = F.pad(y[..., :C].transpose(1, 2), (L.conv.shape[-1] - 1, 0))
        u = F.silu(F.conv1d(u, L.conv, groups=C)).transpose(1, 2)
        q, k, val = u.split([KH * UNIT, KH * UNIT, VH * UNIT], -1)
        z, step, decay = y[..., C:C + W], y[..., C + W:C + W + VH], y[..., C + W + up(VH):C + W + up(VH) + VH]
        one = lambda a: a * torch.rsqrt(a.square().sum(-1, keepdim=True) + 1e-6)
        q = (one(q.reshape(n, T, KH, UNIT)) / UNIT**.5).transpose(1, 2)
        k = one(k.reshape(n, T, KH, UNIT)).transpose(1, 2)
        val, beta, g = val.reshape(n, T, VH, UNIT).transpose(1, 2), step.sigmoid().transpose(1, 2), (L.rate * F.softplus(decay)).transpose(1, 2)
        S, out, eye = torch.zeros(n, VH, UNIT, UNIT, device=dev), [], torch.eye(BLOCK, device=dev)
        many = lambda m: m.repeat_interleave(s, 1)
        for a in range(0, T, BLOCK):
            t = slice(a, a + BLOCK)
            K, Q = k[:, :, t], q[:, :, t]
            cum = g[:, :, t].cumsum(-1)
            fade = (cum[..., :, None] - cum[..., None, :]).tril().exp().tril()
            e, b = cum.exp()[..., None], beta[:, :, t, None]
            lower = b * (many(K @ K.mT) * fade).tril(-1)
            K, qk, Q = many(K), many(Q @ K.mT), many(Q)
            d = torch.linalg.solve_triangular(eye[:len(fade[0, 0]), :len(fade[0, 0])] + lower, b * (val[:, :, t] - e * (K @ S)), upper=False, unitriangular=True)
            out.append(e * (Q @ S) + (qk * fade) @ d)
            last = cum[..., -1:, None]
            S = last.exp() * S + (K * (last - cum[..., None]).exp()).mT @ d
        o = torch.cat(out, 2).transpose(1, 2)
        o = o * torch.rsqrt(o.square().mean(-1, keepdim=True) + self.eps) * L.gnorm * F.silu(z.reshape(n, T, VH, UNIT))
        return o.flatten(2).flatten(0, 1)

    def inside(self, y, L):
        return self.recurrence(y, L) if L.linear else self.attention(y, L)

    def heads(self, L, x):
        """What the heads of the original give for the states x."""
        return self.inside(times(self.unit(x) * L.n1, L.A) + L.shift, L)

    def units(self, L, x):
        """What its hidden units give."""
        return torch.cat([times(gated(times(z, L.M)), L.D) for z in (self.unit(x) * L.n2).split(PART)])

    def layer(self, L, x):
        x = x + times(self.heads(L, x), L.O)
        return x + self.units(L, x)

    def scores(self, h, head):
        return scaled(h, head.T)


# ------------------------------------------------------------------------------------------------------------------------------ statistics
def counts(own):
    """How much the answer after every token counts [rows, T]: only those before a token that the model itself writes, and every row as much as the
    others, however many it has of them."""
    w = torch.zeros(own.shape)
    w[:, :-1] = torch.as_tensor(np.asarray(own))[:, 1:].float()
    w = w / w.sum(1, keepdim=True).clamp(min=1)
    return (w / w.mean()).to(dev)


def words(source):
    return source(WORDS)


def orders(L, s):
    """An order of the hidden units that brings small numbers together, what the layer says about the order of the residual stream, and how many bits
    its matrices need, up to a constant. See `orders` in compress.py."""
    a = L.A.float() * fisher(s['ga']).sqrt() * spread(s['z1'], s['u1'])
    o = L.O.float() * fisher(s['go']).sqrt() * spread(s['z3'], s['u3'])
    ins, outs, need = a.shape[1] * level(a, 1), o.shape[0] * level(o, 0), dict(a=level(a, 0).mean().item(), o=level(o, 0).mean().item())
    del a, o
    m = L.M.float() * fisher(s['gm']).sqrt() * spread(s['z2'], s['u2'])
    small, need['m'] = level(m, 0), level(m, 0).mean().item()
    ins += m.shape[1] * level(m, 1)
    del m
    d = L.D.float() * fisher(s['gd']).sqrt() * spread(s['z4'], s['u4'])
    need['d'] = level(d, 0).mean().item()
    hidden = nest(small.unflatten(0, (-1, 2, 16)).sum(1).flatten(), level(d, 1), 16)
    return hidden, ins, outs + d.shape[0] * level(d, 0), need


def forward(source, net, ids, folder):
    """Runs the original. The states before every layer go to files. Returns the last ones."""
    start, rows = time.time(), chunks(ids.numel(), 4 * net.T)
    W = words(source)
    state = torch.cat([W[x.cpu()].to(dev) for x in ids.flatten().split(8192)]).bfloat16()
    del W
    for i, L in load(source, net, range(net.count)):
        np.save(f'{folder}/{i}.npy', state.view(torch.int16).cpu().numpy())
        for t in rows:
            state[t] = net.layer(L, state[t].float()).bfloat16()
        if i % 4 == 3:
            log(f'forward {i + 1}, {time.time() - start:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
    return state


def ends(source, net, ids, w, state, all):
    """The gradients of the last states: tokens are drawn from the answers of the original. And what the token tables need to know. w: see `counts`.
    all: more texts, which only tell how often every token goes in."""
    head, last = source(HEAD).to(dev).to(HALF), 1 + source(NORM).to(dev).float()
    gen, N, g, nll, S = torch.Generator(dev).manual_seed(0), len(state), torch.empty(state.shape, device=dev), [], {}
    wide, often, second = (torch.zeros(n, device=dev) for n in (len(head), len(head), (net.D, net.D)))
    after, w = torch.cat([ids[:, 1:], ids[:, :1]], 1).flatten(), w.flatten()
    for t in chunks(N, 1024):
        x, c = state[t].float().requires_grad_(), w[t]
        with torch.enable_grad():
            h = net.unit(x) * last
        p = net.scores(h.detach(), head).softmax(-1)
        nll.append(-p.gather(1, after[t, None]).clamp(min=1e-30).log())
        second += (h.detach() * c[:, None]).T @ h.detach()
        often += c @ p
        wide += c @ (p * (1 - p))
        drawn = torch.multinomial(p, 1, generator=gen)
        p.scatter_add_(1, drawn, -torch.ones_like(drawn, dtype=torch.float))
        h.backward(scaled(p.mul_(c[:, None].sqrt()), head))
        g[t] = x.grad
    nll, mine = torch.cat(nll).view(len(ids), -1), (w > 0).view(len(ids), -1)
    mean = lambda m: ' '.join(f'{x:.2f}' for x in ((nll * m).sum(1) / m.sum(1).clamp(min=1)).tolist())
    log(f'mean loss of what the model writes {nll[mine].mean():.4f}, in every text:', mean(mine), '| of what others write:', mean(~mine))
    often = (often / N + torch.bincount(all.flatten(), minlength=len(head)).to(dev) / all.numel()) / 2
    S.update(p=wide / N, often=often, head=second / N, last=last)
    return g, S


def backward(source, net, g, S, folder):
    """Fisher information of the outputs of all matrices, moments of their inputs, orders of the dimensions."""
    N, ins, outs, start = len(g), 0, 0, time.time()
    for i, L in load(source, net, range(net.count - 1, -1, -1)):
        state, s = torch.from_numpy(np.load(f'{folder}/{i}.npy')).to(dev).view(torch.bfloat16), {}

        def add(k, v):
            s[k] = s[k] + v / N if k in s else v / N
        for t in chunks(N, 2 * net.T):
            x = state[t].float().requires_grad_()
            with torch.enable_grad():
                a1 = net.unit(x) * L.n1
                ya = times(a1, L.A) + L.shift
                a3 = net.inside(ya, L)
                r = times(a3, L.O)
                y = x + r
                a2 = net.unit(y) * L.n2
                ym = torch.cat([times(z, L.M) for z in a2.split(PART)])
                a4 = gated(ym)
                u = torch.cat([times(z, L.D) for z in a4.split(PART)])
                out = y + u
            got = torch.autograd.grad(out, [x, ya, r, ym, u], g[t])
            g[t] = got[0]
            for name, z in ('ga', got[1]), ('go', got[2]), ('gm', got[3]), ('gd', got[4]):
                add(name, z.square().sum(0))
            for j, z in (1, a1), (3, a3), (2, a2), (4, a4):
                add(f'z{j}', z.detach().square().sum(0))
                add(f'u{j}', z.detach().sum(0))
            del got, out, u, a4, ym, a2, y, r, a3, ya, a1, x
        s['hidden'], x, y, need = orders(L, s)
        ins, outs = ins + x, outs + y
        S.update({(k, i): v for k, v in s.items()})
        S['need', i] = {k: (v, getattr(L, k.upper()).numel()) for k, v in need.items()}
        if i % 4 == 0:
            log(f'backward {i}, {time.time() - start:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
    S['resid'] = nest(outs, ins, 32)
    S['emb'] = g.T @ g / N
    for k in S['need', 0]:
        log(f'bits that {k} needs, from the first layer on, up to a constant:', ' '.join(f"{S['need', i][k][0]:.1f}" for i in range(net.count)))


class Ordered:
    """The statistics in the order of the compressed file."""

    def __init__(self, S):
        self.S, self.resid = S, S['resid'].to(dev)

    def whole(self, k):
        return self.S[k].to(dev)[self.resid][:, self.resid]

    def layer(self, i):
        s = {k[0]: v.to(dev) for k, v in self.S.items() if isinstance(k, tuple) and k[1] == i and k[0] != 'need'}
        back = pairs(torch.arange(len(s['hidden']), device=dev)).argsort()
        for names, order in ((('go', 'gd', 'z1', 'u1', 'z2', 'u2'), self.resid), (('gm',), back[pairs(s['hidden'])]), (('z4', 'u4'), s['hidden'])):
            for k in names:
                s[k] = s[k][order]
        return s


def statistics(source, rows, own, o):
    """With the last rows. All of them tell how often a token comes."""
    net, ids = Qwen(source, rows.shape[1]), torch.as_tensor(rows[-o.few:], device=dev).long()
    os.makedirs(o.work, exist_ok=True)
    put = lambda v: v.cpu() if torch.is_tensor(v) else v
    if not os.path.exists(o.work + '/all.pt'):
        state = forward(source, net, ids, o.work)
        g, S = ends(source, net, ids, counts(own[-o.few:]), state, torch.as_tensor(rows))
        del state
        backward(source, net, g, S, o.work)
        del g
        torch.save({k: put(v) for k, v in S.items()}, o.work + '/all.pt')
    S = torch.load(o.work + '/all.pt', weights_only=False)
    probe(source, net, S, o)
    torch.save({k: put(v) for k, v in S.items()}, o.statistics)


# --------------------------------------------------------------------------------------------------------------------------------- measure
def measure(source, ids, own, o):
    """How far the answers move if only one part of the model is rounded: the table for the input, the heads of a layer, its hidden units, or the last
    table. The statistics of every part get a factor: the divergence that was found, over the one that they had expected (see glimmer.py)."""
    net, S, N = Qwen(source, ids.shape[1]), torch.load(o.statistics, weights_only=False), ids.size
    ids, start, harm, take = torch.as_tensor(ids, device=dev).long().flatten(), time.time(), {}, lambda k, i: S[k, i].to(dev)
    w = counts(own).flatten().cpu()
    W = words(source)
    parts = ['first'] + [(k, i) for i in range(net.count) for k in 'am']
    Z = torch.empty(1 + len(parts), N, net.D, dtype=torch.bfloat16, device=dev)
    often, size = (S['often'].to(dev) + o.floor).sqrt()[:, None], S['emb'].to(dev).diagonal().clamp(min=0)
    size = (size + .01 * size.mean()).sqrt()
    get = lambda t: W[t.cpu()].to(dev).float()
    some = torch.arange(0, len(W), max(1, len(W) // 8192), device=dev)
    step, x = coarse([(get(some), often[some], size)], o.bits)[2], get(ids)
    y = (x * often[ids] * size / step).round_().mul_(step) / (often[ids] * size)
    Z[0], Z[1], harm['first'] = x, y, ((y - x) * size).square().sum().item() / 2 / N
    del W, x, y
    heads = lambda L, x: x + times(net.heads(L, x), L.O)
    units = lambda L, x: x + net.units(L, x)
    for i, L in load(source, net, range(net.count)):
        ins, outs = lambda j: spread(take(f'z{j}', i), take(f'u{j}', i)), lambda k: fisher(take(k, i)).sqrt()
        a, m = copy.copy(L), copy.copy(L)
        (a.A, a.O), harm['a', i], _ = coarse([(L.A, ins(1), outs('ga')), (L.O, ins(3), outs('go'))], o.bits)
        (m.M, m.D), harm['m', i], _ = coarse([(L.M, ins(2), outs('gm')), (L.D, ins(4), outs('gd'))], o.bits)
        for t in chunks(N, 4 * net.T):
            for v in range(1, 2 + 2 * i):
                Z[v, t] = units(L, heads(L, Z[v, t].float())).to(Z.dtype)
            x = Z[0, t].float()
            y = heads(L, x)
            Z[2 + 2 * i, t], Z[3 + 2 * i, t] = units(L, heads(a, x)).to(Z.dtype), units(m, y).to(Z.dtype)
            Z[0, t] = units(L, y).to(Z.dtype)
        del a, m, L, x, y
        if i % 4 == 3:
            log(f'measured {i + 1}, {time.time() - start:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
    Z, last, head = Z.cpu(), S['last'].to(dev), source(HEAD).to(dev).to(HALF)
    p, C = (S['p'].to(dev) + o.floor).sqrt()[:, None], S['head'].to(dev).diagonal()
    (other,), harm['last'], _ = coarse([(head, p, (C + .01 * C.mean()).sqrt())], o.bits)
    parts, far = parts + ['last'], torch.zeros(len(parts) + 1, N)
    answers = lambda x, table: net.scores(net.unit(x.to(dev).float()) * last, table).log_softmax(-1)
    for t in chunks(N, 256):
        p = answers(Z[0, t], head)
        for v in range(len(parts)):
            q = answers(Z[v + 1, t], head) if v + 1 < len(Z) else answers(Z[0, t], other)
            far[v, t] = (p.exp() * (p - q)).sum(-1).cpu()
    kl = dict(zip(parts, (far @ w / N).tolist()))
    by = {k: max(kl[k], 1e-7) / harm[k] for k in parts}
    show = lambda k: (f'{kl[k]:.5f} ({by[k]:.2g} times what was expected; the median {far[parts.index(k)][w > 0].median():.5f}, where others write '
                      f'{far[parts.index(k)][w == 0].mean():.5f})')
    log('divergence with a rounded first table', show('first'), '| last table', show('last'))
    for i in range(net.count):
        log(f'layer {i}: heads', show(('a', i)), '| hidden units', show(('m', i)))
    more = {k: .5 * math.log2(v) for k, v in by.items()}
    of = dict(a='a', o='a', m='m', d='m')
    for i in range(net.count):
        for k in 'aomd':
            S['g' + k, i] = S['g' + k, i] * by[of[k], i]
        S['need', i] = {k: (v + more[of[k], i], n) for k, (v, n) in S['need', i].items()}
    S['probe'] = [(i, k, at + more[of[k], i], b) for i, k, at, b in S['probe']]
    S['emb'], S['head'], S['measured'] = S['emb'] * by['first'], S['head'] * by['last'], dict(kl=kl, harm=harm, far=far)
    for k in 'aomd':
        log(f'bits that {k} needs now, from the first layer on, up to a constant:', ' '.join(f"{S['need', i][k][0]:.1f}" for i in range(net.count)))
    torch.save(S, o.out)


# -------------------------------------------------------------------------------------------------------------------------------- rounding
def press(net, L, s, X, Y, samples, step, o, keep=True):
    """Fits and rounds the matrices of a layer. X, Y [rows, D]: the states of the original and of the rounded model before the layer, and then those
    after it. The first `samples` rows are used, the others are tests. Returns what `ready` needs, and the bits and the count of the numbers of every
    matrix."""
    CH, bits = chunks(len(X), 4 * net.T), {}
    learn = [t for t in CH if t.start < samples]
    assert samples == len(X) or samples % (4 * net.T) == 0
    state = lambda Z, t: Z[t].to(dev).float()
    ones = lambda t: torch.ones(t.stop - t.start, device=dev)

    def product(name, m, half, imp, pull, crossed=False, shift=None):
        """crossed: the targets are what the same matrix makes of the inputs of the original. shift: is added to them."""
        (xx, xy, mx, my), W0 = m.get(), half.float()
        if crossed:
            xy, my = xy @ W0, my @ W0
        if shift is not None:
            my = my + shift
        W, U = fit(xx, xy, W0, o.damp, pull)
        del xx, xy, W0
        p = Rounded(W[None], U[None], step * U.diagonal()[None], (.5 / fisher(imp).sqrt())[None], o.lam)
        bits[name] = p.bits.sum().item(), W.numel()
        return p.center(mx[None], my[None])

    # queries, keys, values and gates, or what a recurrence needs
    m = Moments(s['z1'], s['u1'], net.D)
    for t in learn:
        m.add(net.unit(state(Y, t)) * L.n1, net.unit(state(X, t)) * L.n1, ones(t))
    fa = product('a', m, L.A, s['ga'], o.damp, True, L.shift)
    inside = lambda y: net.inside(fa(net.unit(y) * L.n1), L)
    # what follows the heads: towards the residual stream of the original
    for t in CH:
        x = state(X, t)
        X[t] = (x + times(net.heads(L, x), L.O)).to(X.device, X.dtype)
    m = Moments(s['z3'], s['u3'], net.D)
    for t in learn:
        y = state(Y, t)
        m.add(inside(y), state(X, t) - y, ones(t))
    fo = product('o', m, L.O, s['go'], o.pull)
    for t in CH:
        y = state(Y, t)
        Y[t] = (y + fo(inside(y))).to(Y.dtype)
    # hidden units
    m = Moments(s['z2'], s['u2'], net.D)
    for t in learn:
        m.add(net.unit(state(Y, t)) * L.n2, net.unit(state(X, t)) * L.n2, ones(t))
    fm = product('m', m, L.M, s['gm'], o.damp, True)
    for t in CH:
        x = state(X, t)
        X[t] = (x + net.units(L, x)).to(X.device, X.dtype)
    # what follows them
    m = Moments(s['z4'], s['u4'], net.D)
    for t in learn:
        y = state(Y, t)
        for z, u in zip((net.unit(y) * L.n2).split(PART), (state(X, t) - y).split(PART)):
            m.add(gated(fm(z)), u, torch.ones(len(z), device=dev))
    fd = product('d', m, L.D, s['gd'], o.pull)
    units = lambda y: torch.cat([fd(gated(fm(z))) for z in (net.unit(y) * L.n2).split(PART)])
    for t in CH:
        y = state(Y, t)
        Y[t] = (y + units(y)).to(Y.dtype)
    if not keep:
        return None, bits
    f = lambda x: x.cpu().numpy()
    hidden = torch.ones(L.M.shape[1], device=dev).view(-1, 2, 16)
    hidden[:, 1] = fd.a[0].view(-1, 16)  # the scales of the hidden units go into one of their two factors
    inputs = lambda p, n: (f(n * p.a[0]), f(p.zero[0] * p.a[0]))
    (n1, z1), (n2, z2) = inputs(fa, L.n1), inputs(fm, L.n2)
    record = dict(m=[fa.parts(), fo.parts(), fm.parts(unit=hidden.flatten()), fd.parts()], n1=n1, z1=z1, n2=n2, z2=z2, zd=f(fd.zero[0] * fd.a[0]),
                  zo=f(fo.zero[0] * fo.a[0]), attends=not L.linear)
    if L.linear:  # the vector of the norm of every head goes into the scales of the inputs of O
        record.update(ao=f(fo.a[0] * L.gnorm.repeat(net.VH)), conv=f(L.conv[:, 0].T), rate=f(L.rate))
    else:
        record.update(ao=f(fo.a[0]), nq=f(L.qn).reshape(1, -1).repeat(net.G, 0), nk=f(L.kn).reshape(1, -1).repeat(net.G, 0))
    return record, bits


# ------------------------------------------------------------------------------------------------------------------------------------ size
def room(S, o):
    """Bits for all numbers. The vocabulary, vectors and directories need the rest of the file, about."""
    return 8 * (o.size * 1e9 - 75 * len(S['p']))


def probe(source, net, S, o):
    """How many bits the matrices of some layers get with two steps. The texts are those of the statistics."""
    stats, S['probe'], step = Ordered(S), [], o.step
    aim = room(S, o) / (sum(n for i in range(net.count) for _, n in S['need', i].values()) + 2 * net.D * len(S['p']))
    for i, L in load(source, net, sorted({net.count * k // 8 for k in (1, 3, 5, 7)})):
        s, tick = stats.layer(i), time.time()
        L.reorder(stats.resid, s['hidden'])
        x = torch.from_numpy(np.load(f'{o.work}/{i}.npy')).to(dev).view(torch.bfloat16)[:, stats.resid]

        def look(step):
            _, bits = press(net, L, s, x.clone(), x.clone(), len(x), step, o, False)
            log(f'layer {i}, step {step:.2g}:', ' '.join(f'{k} {b / n:.2f}' for k, (b, n) in bits.items()), f'{time.time() - tick:.0f} s')
            return bits
        bits, tries = look(step), 0
        while not S['probe'] and tries < 5:  # the first layer shows which steps give about the bits that there will be: half a bit more, half a bit less
            more = sum(b for b, _ in bits.values()) / sum(n for _, n in bits.values()) - aim - .5
            if abs(more) < .5:
                break
            step, tries = step * 2**more, tries + 1
            bits = look(step)
        for v, got in (step, bits), (2 * step, look(2 * step)):
            S['probe'] += [(i, k, math.log2(v), b / n) for k, (b, n) in got.items()]


# ------------------------------------------------------------------------------------------------------------------------------------- run
def compare(net, X, Y, first, second, ids, kinds, own):
    """The answers for the last states X and Y, with a table and a vector each. Those count that come before a token that the model itself writes. Of rows
    whose kind begins with `public` only the tokens 256 to 510 count, as in the comparisons of GGUF files with llama.cpp."""
    sums = {}
    for r, kind in enumerate(kinds):
        at = torch.arange(256, 511, device=dev) if kind.startswith('public') else torch.as_tensor(np.flatnonzero(own[r][1:]), device=dev)
        if not len(at):
            continue
        v = torch.zeros(4, dtype=torch.float64, device=dev)
        for a in chunks(len(at), 256):  # the scores for all tokens at 256 places at a time: for a whole text they would not fit in the memory of the card
            k, after = r * net.T + at[a], ids[r, at[a] + 1, None]
            p, q = (net.scores(net.unit(Z[k.to(Z.device)].to(dev).float()) * last, head).log_softmax(-1) for Z, (head, last) in ((X, first), (Y, second)))
            v += torch.stack([(p.exp() * (p - q)).sum(-1).sum(), -p.gather(1, after).sum(), -q.gather(1, after).sum(),
                              (p.argmax(-1) == q.argmax(-1)).float().sum()]).double()
            del p, q
        sums.setdefault(kind, []).append((v / len(at)).tolist())
    for name, some in ('all others', [k for k in sums if not k.startswith('public')]), ('all public', [k for k in sums if k.startswith('public')]):
        if some:
            sums[name] = [np.mean(sums[k], 0) for k in some]  # every kind counts the same
    for name, v in sums.items():
        kl, a, b, same = np.mean(v, 0)
        log(f'  {name:12s} KL {kl:.4f}  loss {a:.4f} -> {b:.4f}  same first choice {same:.3f}')


def run(source, train, test, kinds, own, o):
    net, S = Qwen(source, train.shape[1]), torch.load(o.statistics, weights_only=False)
    stats, start, out = Ordered(S), time.time(), Parts(o.parts)
    resid = stats.resid
    ids, samples = torch.as_tensor(np.concatenate([train, test]), device=dev).long(), train.size
    left, begin = room(S, o), 0
    if again := out.again():
        begin, X, Y, (first, second, rate, total) = again
        log(f'goes on with layer {begin}')
    else:
        step = Rate(S, net.count, .9 * left).step(0)
        # The table for the input stays on the disk when the engine runs, the other one is needed for every token.
        W = words(source)
        X = torch.empty(ids.numel(), net.D, dtype=torch.bfloat16)
        X = X.pin_memory() if dev == 'cuda' else X
        for t in chunks(len(X), 8192):
            X[t] = W[ids.flatten()[t].cpu()].to(dev)[:, resid].bfloat16().cpu()
        first = Words(W, resid, stats.whole('emb'), S['often'].to(dev) + o.floor, step * o.words, o, f'{o.parts}/first.npy')
        Y = first.table(torch.bfloat16)[ids.flatten()]
        W = source(HEAD)
        second = Words(W, resid, stats.whole('head'), S['p'].to(dev) + o.floor, step * o.words, o, f'{o.parts}/last.npy')
        del W
        log(f'token tables: {first.bits / first.count:.2f} and {second.bits / second.count:.2f} bits, {(first.bits + second.bits) / 8e9:.3f} GB')
        rate, total = Rate(S, net.count, left - first.bits - second.bits), {}
    for i, L in load(source, net, range(begin, min(net.count, o.stop or net.count))):
        tick, s, step = time.time(), stats.layer(i), rate.step(i)
        torch.cuda.reset_peak_memory_stats() if dev == 'cuda' else None
        L.reorder(resid, s['hidden'])
        record, bits = press(net, L, s, X, Y, samples, step, o)
        rate.done(i, step, bits)
        out.layer(i, record)
        del record
        for k, (b, n) in bits.items():
            a = total.setdefault(k, [0., 0])
            a[0], a[1] = a[0] + b, a[1] + n
        far = torch.cat([power(Y[t].float() - (x := X[t].to(dev).float())) / power(x) for t in chunks(len(X), 4 * net.T)])
        log(f'layer {i} ({"recurrence" if L.linear else "attention"}), step {step:.3g}:', ' '.join(f'{k} {b / n:.2f}' for k, (b, n) in bits.items()),
            f'| error {far[:samples].mean():.4f}, new texts {far[samples:].mean():.4f} | {time.time() - tick:.0f} s, '
            f'{torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
        if (i + 1) % o.every == 0 or i + 1 in (o.stop, net.count):
            out.keep(i + 1, X, Y, (first, second, rate, total))
    if o.stop and o.stop < net.count:
        return log(f'stopped before layer {o.stop}')
    # the last vector, fitted again
    last, xy, xx = S['last'].to(dev)[resid], 0, 0
    for t in chunks(samples, 4 * net.T):
        x, y = net.unit(X[t].to(dev).float()), net.unit(Y[t].float())
        xy, xx = xy + (x * y).sum(0), xx + y.square().sum(0)
    again = last * (1 + (xy - xx) / (xx + .02 * xx.mean()))
    out.finish()
    f, c = lambda x: x.cpu().numpy(), net.c
    kind, scale, order = second.parts()[1:]
    out.save('whole', dict(kv=net.G, heads=net.H, head=net.HD, hidden=net.F, eps=net.eps, speed=net.speed, keys=net.KH, twins=net.VH // net.KH,
                           asks=ASKS, norm=f(again * second.a), input=f(first.a), first=first.parts()[1:], table=(kind, scale, order),
                           kinds=list(net.kinds), note=dict(size=o.size, rows=len(train), length=net.T)))
    bits, count = (sum(v[j] for v in total.values()) for j in (0, 1))
    log(' '.join(f'{k} {b / n:.3f}' for k, (b, n) in total.items()), f'| {bits / count:.3f} bits for each of {count / 1e9:.2f} billion weights, '
        f'{(bits + first.bits + second.bits) / 8e9:.3f} GB, {time.time() - start:.0f} s')
    if o.keep:
        torch.save(dict(want=X[samples:], got=Y[samples:].cpu(), resid=resid.cpu(), ids=ids[len(train):].cpu(), kinds=kinds), o.keep)
    X, Y, L, x, y = X[samples:].to(dev), Y[samples:].clone(), None, None, None
    head = source(HEAD).to(dev)[:, resid].to(HALF)
    compare(net, X, Y, (head, last), (second.table(HALF), again), ids[len(train):], kinds, own)


def join(source, o):
    """Writes the file."""
    from zerodram.large import write_large
    start, get = time.time(), lambda x: pickle.load(open(f'{o.parts}/{x}.pickle', 'rb'))
    m, layers = get('whole'), []
    for i in range(len(m['kinds'])):
        l = get(i)
        layers.append(l | dict(ready=[(np.load(f'{o.parts}/{i}-{j}.npy', mmap_mode='r'), *x) for j, x in enumerate(l['ready'])]))
    for k, name in ('table', 'last'), ('first', 'first'):
        m[k] = np.load(f'{o.parts}/{name}.npy', mmap_mode='r'), *m[k]
    note = dict(kind='large', name='Qwen3.8-27B', license='Apache-2.0', origin='https://huggingface.co/Qwen/Qwen3.8-27B',
                changes='weights rounded and fitted anew', options=m.pop('note'))
    text = None
    if o.text:
        from zerodram.text import from_json
        folder = os.path.join(o.parts, 'tokenizer')
        os.makedirs(folder, exist_ok=True)
        for name in 'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja':
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(source.read(name))
        # With its default effort the template puts an instruction into the system message, which the texts of a file cannot say. 'medium' adds none.
        text = from_json(os.path.join(folder, 'tokenizer.json'), values=dict(reasoning_effort='medium'))
    kinds = m.pop('kinds')
    # Its attentions see the whole text, so their index reaches as far as the conversation. There are no experts.
    dense = dict(keys=m.pop('keys'), twins=m.pop('twins'), asks=m.pop('asks'), reach=o.positions, looks=[k == 'full_attention' for k in kinds])
    n = write_large(o.out, m | dict(layers=layers, dense=dense, top=0), (), o.positions, text, note, os.cpu_count())
    log(f'{o.out}: {n / 1e9:.3f} GB, {time.time() - start:.0f} s')


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0], formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('task', choices=['statistics', 'measure', 'run', 'join'])
    p.add_argument('model', help='the original: a folder, or its place on huggingface.co')
    p.add_argument('--data', help='texts of qwen38_texts.py')
    p.add_argument('--statistics', help='file of the statistics')
    p.add_argument('--work', default='states', help='statistics: folder for states, 10 kB for every token and layer')
    p.add_argument('--parts', help='folder for finished layers')
    p.add_argument('--rows', type=int, default=192, help='run: sample texts, a multiple of 4')
    p.add_argument('--few', type=int, default=20, help='statistics: sample texts, the last ones')
    p.add_argument('--length', type=int, default=2048, help='tokens of a text')
    p.add_argument('--size', type=float, default=9.6, help='GB of the file')
    p.add_argument('--step', type=float, default=1e-5, help='statistics: harm that a rounding may do, for the first trial')
    p.add_argument('--words', type=float, default=1, help='times the step for the token tables')
    p.add_argument('--floor', type=float, default=4e-6, help='least importance of a token')
    p.add_argument('--lam', type=float, default=.5, help='price of a bit in steps^2')
    p.add_argument('--damp', type=float, default=.1, help='pull to the original weights, and noise on the inputs')
    p.add_argument('--pull', type=float, default=.3, help='the same for what goes into the residual stream')
    p.add_argument('--keep', help='run: file for the last states')
    p.add_argument('--every', type=int, default=8, help='run: after so many layers all that is needed to go on another time is kept in PARTS')
    p.add_argument('--stop', type=int, default=0, help='run: stop before this layer. The same command without it goes on from there')
    p.add_argument('--bits', type=float, default=2.3, help='measure: for the numbers of the rounded part')
    p.add_argument('--out', help='join: the weight file. measure: file for the better statistics')
    p.add_argument('--positions', type=int, default=131072, help='join: longest conversation')
    p.add_argument('--no-text', dest='text', action='store_false', help='join: the file gets no vocabulary')
    o = p.parse_args()
    log(' '.join(f'{k}={v}' for k, v in vars(o).items()))
    source = Source(o.model)
    if o.task == 'join':
        return join(source, o)
    data = np.load(o.data)
    rows, test = data['train'][:, :o.length], data['test'][:, :o.length]
    own, own_test = data['own'][:, :o.length], data['own_test'][:, :o.length]
    if o.task == 'statistics':
        return statistics(source, rows, own, o)
    if o.task == 'measure':
        some = slice(None, 12 * max(1, len(rows) // 12), max(1, len(rows) // 12))
        a = min(256, max(0, rows.shape[1] - 512))  # from token 256 on, where texts are long enough
        return measure(source, rows[some, a:a + 512], own[some, a:a + 512], o)
    assert o.rows + o.few <= len(rows) and o.rows % 4 == 0
    run(source, rows[:o.rows], test, [str(x) for x in data['names']], own_test, o)


if __name__ == '__main__':
    main()
