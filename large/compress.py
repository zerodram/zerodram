"""Compresses large models of the Qwen3 family, with experts or without, on a GPU. See README.md.

    compress.py statistics MODEL --data TEXTS.npz --statistics FILE.pt
    compress.py run MODEL --data TEXTS.npz --statistics FILE.pt --parts FOLDER [--tune FOLDER]
    compress.py join MODEL --parts FOLDER [--tuned FILE.pt] --out FILE.zdram
    compress.py compare MODEL --data TEXTS.npz --gguf FILE[,FILE ...]

MODEL is a folder with the original weights (safetensors), config.json and tokenizer.json."""
import argparse
import concurrent.futures
import ctypes
import json
import mmap
import os
import pickle
import shutil
import subprocess
import tempfile
import time

import numpy as np
import torch
import torch.nn.functional as F
from safetensors import safe_open

import zerodram as zd
from zerodram.core import library
from zerodram.large import speeds

torch.set_grad_enabled(False)
torch.backends.cuda.matmul.allow_tf32 = False
HERE = os.path.dirname(os.path.abspath(__file__))
dev = 'cuda' if torch.cuda.is_available() else 'cpu'  # a processor is enough for the small models of tests


def careful(f):
    """Products with all bits of FP32, also with --fast: for what small errors could spoil."""
    def g(*a, **k):
        old, torch.backends.cuda.matmul.allow_tf32 = torch.backends.cuda.matmul.allow_tf32, False
        try:
            return f(*a, **k)
        finally:
            torch.backends.cuda.matmul.allow_tf32 = old
    return g


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


# ---------------------------------------------------------------------------------------------------------- weights
class Files:
    def __init__(self, path):
        self.path, self.handles = path, {}
        self.config = json.load(open(f'{path}/config.json'))
        index = f'{path}/model.safetensors.index.json'
        if os.path.exists(index):
            self.where = json.load(open(index))['weight_map']
        else:
            with safe_open(f'{path}/model.safetensors', 'pt') as f:
                self.where = {k: 'model.safetensors' for k in f.keys()}

    def __contains__(self, name):
        return name in self.where

    pool = concurrent.futures.ThreadPoolExecutor(8)

    def __call__(self, name, where=dev):
        """A tensor on a device, or copied into another tensor."""
        f = self.where[name]
        if f not in self.handles:
            self.handles[f] = safe_open(f'{self.path}/{f}', 'pt', device='cpu')
        t = self.handles[f].get_tensor(name)
        return where.copy_(t) if torch.is_tensor(where) else t.to(where)

    # What is different in other families, see minicpm.py.

    def net(self, T):
        return Net(self.config, T)

    def layer(self, i):
        return Layer(self, i)

    def text(self):
        """The vocabulary for the file, and the numbers that the tokens get there, or None if they stay the same."""
        from zerodram.text import from_json
        return from_json(f'{self.path}/tokenizer.json'), None


class Gguf:
    """The weights of a GGUF file (or of its parts) under the names of the original."""
    NAMES = dict(self_attn_q_proj='attn_q', self_attn_k_proj='attn_k', self_attn_v_proj='attn_v',
                 self_attn_o_proj='attn_output', self_attn_q_norm='attn_q_norm', self_attn_k_norm='attn_k_norm',
                 input_layernorm='attn_norm', post_attention_layernorm='ffn_norm', mlp_gate='ffn_gate_inp',
                 mlp_gate_proj='ffn_gate', mlp_up_proj='ffn_up', mlp_down_proj='ffn_down')

    layer = Files.layer

    def __init__(self, paths, config):
        from gguf import GGUFReader
        self.items, self.config = {}, config
        for p in paths:
            self.items.update({t.name: t for t in GGUFReader(p).tensors})

    def find(self, name):
        name = name.removesuffix('.weight')
        top = {'model.embed_tokens': 'token_embd', 'lm_head': 'output', 'model.norm': 'output_norm'}
        if name in top:
            return top[name] + '.weight', None
        _, _, i, rest = name.split('.', 3)
        if '.experts.' in rest:
            _, _, e, x = rest.split('.')
            return f'blk.{i}.ffn_{x.removesuffix("_proj")}_exps.weight', int(e)
        return f'blk.{i}.{self.NAMES[rest.replace(".", "_")]}.weight', None

    def __contains__(self, name):
        return self.find(name)[0] in self.items

    def __call__(self, name, where=dev):
        from gguf import quants
        key, e = self.find(name)
        t = self.items[key]
        x = t.data if e is None else t.data[e]
        t = torch.from_numpy(np.array(quants.dequantize(x, t.tensor_type), 'f'))
        return where.copy_(t) if torch.is_tensor(where) else t.to(where)

    def size(self):
        return sum(t.n_bytes for t in self.items.values())


def pairs(order):
    """Columns of gate and up for hidden units in some order [.., h]: 16 gates, then the 16 matching columns of up."""
    x = order.view(*order.shape[:-1], -1, 16)
    return torch.stack([x, x + order.shape[-1]], -2).flatten(-3)


class Layer:
    """Matrices are [inputs, outputs]. A: queries, keys, values. M [E, D, 2h]: gate and up. D [E, h, D]. On the GPU they
    are in the order of the file: 16 cosine parts and 16 sine parts of queries and keys, 16 gates and 16 columns of
    up."""

    def __init__(self, files, i):
        p = f'model.layers.{i}.'
        t = lambda name: files(p + name + '.weight', 'cpu')
        self.A = torch.cat([t('self_attn.q_proj'), t('self_attn.k_proj'), t('self_attn.v_proj')]).T.contiguous()
        self.O = t('self_attn.o_proj').T.contiguous()
        self.qn, self.kn = t('self_attn.q_norm'), t('self_attn.k_norm')
        self.n1, self.n2 = t('input_layernorm'), t('post_attention_layernorm')
        if p + 'mlp.gate.weight' in files:
            E = files.config['num_experts']
            self.R = t('mlp.gate').T.contiguous()
            g = files(p + 'mlp.experts.0.gate_proj.weight', 'cpu')
            h, D = g.shape
            self.M = torch.empty(E, 2 * h, D, dtype=g.dtype)
            self.D = torch.empty(E, D, h, dtype=g.dtype)

            def one(e):
                q = p + f'mlp.experts.{e}.'
                files(q + 'gate_proj.weight', self.M[e, :h])
                files(q + 'up_proj.weight', self.M[e, h:])
                files(q + 'down_proj.weight', self.D[e])
            list(Files.pool.map(one, range(E)))
        else:
            self.R = None
            self.M = torch.cat([t('mlp.gate_proj'), t('mlp.up_proj')])[None]
            self.D = t('mlp.down_proj')[None]

    def cuda(self, net):
        for k in ('A', 'O', 'R', 'qn', 'kn', 'n1', 'n2'):
            v = getattr(self, k)
            setattr(self, k, None if v is None else v.to(dev).float())
        fast, h = net.fast, self.M.shape[1] // 2
        heads = torch.arange(self.A.shape[1] // net.HD, device=dev)[:, None] * net.HD
        turned = torch.cat([(heads[:net.H + net.G] + fast).flatten(),
                            (heads[net.H + net.G:] + torch.arange(net.HD, device=dev)).flatten()])
        self.A = self.A[:, turned]
        if self.qn is not None:
            self.qn, self.kn = self.qn[fast], self.kn[fast]
        self.M = self.M.to(dev)[:, pairs(torch.arange(h, device=dev))].transpose(1, 2).contiguous()
        self.D = self.D.to(dev).transpose(1, 2).contiguous()
        return self

    def reorder(self, net, resid, value, hidden):
        """New numbers for the dimensions of the residual stream [D], of the values [G, HD], of the hidden units [E, h].
        """
        columns, heads = places(net, value, self.A.shape[1] > sum(net.cut[:3]))
        self.A = self.A[resid][:, columns]
        self.O, self.n1, self.n2 = self.O[heads][:, resid], self.n1[resid], self.n2[resid]
        if self.R is not None:
            self.R = self.R[resid]
        h = hidden.shape[1]
        back = pairs(torch.arange(h, device=dev)).argsort()  # where a column is now
        for e in range(len(self.M)):
            self.M[e] = self.M[e][resid][:, back[pairs(hidden[e])]]
            self.D[e] = self.D[e][hidden[e]][:, resid]

    def m(self, e):
        return self.M[e].float()

    def d(self, e):
        return self.D[e].float()


class Loader:
    """Layers in some order, the next one is read ahead."""

    def __init__(self, files, net, order):
        self.files, self.net, self.order = files, net, list(order)
        self.pool = concurrent.futures.ThreadPoolExecutor(1)

    def __iter__(self):
        wait = self.pool.submit(self.files.layer, self.order[0])
        for k, i in enumerate(self.order):
            layer = wait.result().cuda(self.net)
            wait = self.pool.submit(self.files.layer, self.order[k + 1]) if k + 1 < len(self.order) else None
            yield i, layer
            del layer
        self.pool.shutdown()


# ------------------------------------------------------------------------------------------------------------- net
class Net:
    def __init__(self, c, T):
        self.H, self.G, self.D = c['num_attention_heads'], c['num_key_value_heads'], c['hidden_size']
        self.HD = c.get('head_dim') or self.D // self.H
        self.T, self.eps, self.E = T, c['rms_norm_eps'], c.get('num_experts', 0)
        self.top = c.get('num_experts_per_tok', 1)
        self.share = 0.  # the student leaves out experts with a smaller share
        x = torch.arange(self.HD // 2, device=dev).view(-1, 16)
        self.fast = torch.stack([x, x + self.HD // 2], 1).flatten()  # order of the dimensions of queries and keys
        rope = c | (c.get('rope_scaling') or c.get('rope_parameters') or {})
        kind, stretch = rope.get('rope_type', 'default'), None
        assert kind in ('default', 'yarn'), kind
        if kind == 'yarn':
            stretch = (rope['factor'], rope['original_max_position_embeddings'], rope.get('beta_fast', 32),
                       rope.get('beta_slow', 1))
        self.speed = speeds(rope['rope_theta'], self.HD, stretch)
        turn = torch.arange(T, device=dev)[:, None] * torch.tensor(self.speed, dtype=torch.float32, device=dev)
        self.cos, self.sin = turn.cos().view(T, -1, 16), turn.sin().view(T, -1, 16)
        self.cut = [self.H * self.HD, self.G * self.HD, self.G * self.HD]
        self.more = {}  # what else `write_large` has to know

    def rms(self, x):
        return (x.square().mean(-1, keepdim=True) + self.eps).sqrt()

    def turn(self, x):
        u, v = x.unflatten(-1, (-1, 2, 16)).unbind(-2)
        return torch.stack([u * self.cos - v * self.sin, v * self.cos + u * self.sin], -2).flatten(-3)

    def split(self, Y, L):
        part = lambda x, n: x.view(-1, self.T, n, self.HD).transpose(1, 2)
        q, k, v = Y.split(self.cut, -1)
        q, k, v = part(q, self.H), part(k, self.G), part(v, self.G)
        return self.turn(q / self.rms(q) * L.qn), self.turn(k / self.rms(k) * L.kn), v

    def attend(self, q, k, v):
        s = self.H // self.G
        h = F.scaled_dot_product_attention(q, k.repeat_interleave(s, 1), v.repeat_interleave(s, 1), is_causal=True)
        return h.transpose(1, 2).reshape(-1, self.H * self.HD)

    def attention(self, Y, L):
        return self.attend(*self.split(Y, L))

    def route(self, logits):
        v, i = logits.topk(self.top, -1)
        return i, v.softmax(-1)

    def student(self, logits):
        """The routes of the student. Left out: number E and share 0."""
        i, s = self.route(logits)
        out = s < self.share
        return i.masked_fill(out, self.E), s.masked_fill(out, 0.)

    def routes(self, z, L):
        """Experts [N, top] and their shares."""
        if L.R is None:
            one = torch.zeros(len(z), 1, dtype=torch.long, device=dev)
            return one, torch.ones(len(z), 1, device=dev)
        return self.route(z @ L.R)

    def packed(self, L, record, experts):
        """A layer as the file has it. experts: arguments of large.expert."""
        if L.R is not None:
            return record, experts
        (gate, down, zd), = experts
        return record | dict(m=record['m'] + [gate, down], zd=zd), ()


def gated(y):
    g, u = y.unflatten(-1, (-1, 2, 16)).unbind(-2)
    return (F.silu(g) * u).flatten(-2)


def groups(idx, E):
    """For every expert the rows that use it: (rows, slot) as a list. Numbers from E on do not count."""
    flat = idx.flatten()
    order = flat.argsort(stable=True)
    ends = torch.bincount(flat, minlength=E)[:E].cumsum(0).tolist()
    top = idx.shape[1]
    out, a = [], 0
    for b in ends:
        o = order[a:b]
        out.append((o // top, o % top))
        a = b
    return out


def mixture(z, L, idx, share):
    out = torch.zeros_like(z)
    for e, (row, slot) in enumerate(groups(idx, len(L.M))):
        if len(row):
            out.index_add_(0, row, gated(z[row] @ L.m(e)) @ L.d(e) * share[row, slot, None])
    return out


def layer(net, L, x):
    """The states [N, D] after a layer."""
    x = x + net.attention(x / net.rms(x) * L.n1 @ L.A, L) @ L.O
    z = x / net.rms(x) * L.n2
    return x + mixture(z, L, *net.routes(z, L))


def chunks(n, size):
    return [slice(a, min(n, a + size)) for a in range(0, n, size)]


# ------------------------------------------------------------------------------------------------------ statistics
def fisher(g, floor=.1):
    return g + floor * g.mean(-1, keepdim=True)


def level(x, axis):
    return (x.square().mean(axis).sqrt() + 1e-12).log2()


def nest(first, second, size):
    """An order for a dimension with two uses: sorted by `first`, then every group of `size` sorted by `second`."""
    x = first.argsort(stable=True).view(-1, size)
    return x.gather(1, second[x].argsort(dim=1, stable=True)).flatten()


def spread(second, mean):
    """Size of inputs [.., 1] from their moments."""
    v = (second - mean.square()).clamp(min=0)
    return (v + .01 * v.mean()).sqrt()[:, None]


class Shapes:
    """The usual size of the dimensions of keys and values, relative to the others of a head."""

    def __init__(self):
        self.sums = [0, 0]

    def add(self, k, v):
        for i, x in enumerate((k, v)):
            self.sums[i] = self.sums[i] + x[:, :, 1:].square().sum((0, 2))

    def get(self):
        k, v = self.sums
        k = k.unflatten(-1, (-1, 2, 16)).mean(-2, keepdim=True).expand(-1, -1, 2, -1).flatten(-3)  # one for a pair
        return [(x / x.mean(1, keepdim=True)).sqrt() for x in (k, v)]


def places(net, value, gates):
    """The columns of A for an order of the values [G, HD], and the outputs of the heads."""
    n, own = (net.H + net.G) * net.HD, torch.arange(net.G, device=dev)[:, None] * net.HD
    heads = (torch.arange(net.H, device=dev)[:, None] * net.HD + value.repeat_interleave(net.H // net.G, 0)).flatten()
    parts = [torch.arange(n, device=dev), n + (own + value).flatten(), n + net.G * net.HD + heads]
    return torch.cat(parts[:2 + gates]), heads


def orders(net, L, s):
    """Orders of values and hidden units that bring small numbers together, and what the layer says about the order of
    the residual stream: levels of its dimensions as inputs and as outputs, times the number of weights."""
    a = L.A * fisher(s['ga']).sqrt() * spread(s['z1'], s['u1'])
    o = L.O * fisher(s['go']).sqrt() * spread(s['z3'], s['u3'])
    G, H, HD = net.G, net.H, net.HD
    size, use = level(a[:, (H + G) * HD:(H + 2 * G) * HD], 0).view(G, HD), level(o, 1).view(G, H // G, HD).mean(1)
    value = torch.stack([nest(size[g], use[g], 32) for g in range(G)])
    ins, outs = a.shape[1] * level(a, 1), o.shape[0] * level(o, 0)
    if L.R is not None:
        ins += L.R.shape[1] * level(L.R * fisher(s['gr']).sqrt() * spread(s['z2'], s['u2']), 1)
    hidden = []
    for e in range(len(L.M)):
        m = L.m(e) * fisher(s['gm'][e]).sqrt() * spread(s['z2'], s['u2'])
        d = L.d(e) * fisher(s['gd'][e]).sqrt() * s['hid'][e].sqrt()[:, None]
        hidden.append(nest(level(m, 0).unflatten(0, (-1, 2, 16)).sum(1).flatten(), level(d, 1), 16))
        ins += m.shape[1] * level(m, 1)
        outs += d.shape[0] * level(d, 0)
    return value, torch.stack(hidden), ins, outs


def aside(x, folder):
    """A copy in a file without a name: the states after all layers are more than the main memory of a small machine."""
    with tempfile.TemporaryFile(dir=folder) as f:
        f.truncate(x.nbytes)
        return torch.frombuffer(mmap.mmap(f.fileno(), x.nbytes), dtype=x.dtype).view(x.shape).copy_(x)


OWN = 1 << 30  # the sign of a token that the model itself writes


def signed(tokens, start, stop, first):
    """A conversation, with the sign OWN on the tokens that the model itself writes. start: token at the beginning of a message, stop: at the end of what
    one side says. first(tokens, i): where the model begins to write in the message that begins at i, or None if somebody else speaks there."""
    out, begin = [], None
    for i, x in enumerate(tokens):
        if x == start and begin is None:
            begin = first(tokens, i)
        out.append(x if begin is None or i < begin else x | OWN)
        if x == stop:
            begin = None
    return out


def weights(own):
    """How much the answer after every token counts [rows, T], 1 on average. own: which tokens the model itself writes. What people, tools and pages say in
    a conversation has never been its task to guess. It does that badly, and other guesses come out after the smallest rounding: for MiniCPM5 the answers
    there moved 75 times as far as its own words. With them most bits would go to where they are of no use."""
    w = torch.zeros(own.shape)
    w[:, :-1] = torch.as_tensor(np.asarray(own))[:, 1:].float()
    return (w / w.mean()).to(dev)


def statistics(files, ids, out, layers=None, more=None, batch=0, own=None):
    """What the compression needs to know: Fisher information of the outputs of all products and of the cache, moments
    of the inputs, routes, orders of the dimensions. ids [rows, T]. more: texts for the tuning, only the answers of the
    original are kept. batch: so many at once. Every expert of a token needs memory until their gradients are there, so there are fewer of
    them if a token has more experts. own: see weights."""
    c = files.config
    net, count = files.net(ids.shape[1]), layers or c['num_hidden_layers']
    T, D, batch = net.T, net.D, batch or max(1, 128 // net.top)
    ids, counts = torch.as_tensor(ids, device=dev).long(), weights(np.ones(ids.shape, bool) if own is None else own)
    N, parts = ids.numel(), chunks(len(ids), batch)
    table = files('model.embed_tokens.weight').float()
    folder = os.path.dirname(os.path.abspath(out))
    states = [[aside(table[ids[p].flatten()].bfloat16(), folder) for p in parts]]
    more = torch.as_tensor(more if more is not None and len(more) else ids[:0].cpu(), device=dev).long()
    extra = [table[more[p].flatten()].bfloat16() for p in chunks(len(more), 64)]  # they stay on the GPU
    del table
    S = dict(N=N)
    start = time.time()
    for i, L in Loader(files, net, range(count)):
        nxt, routes, shapes = [], [], Shapes()
        z = {k: 0 for k in ('z1', 'u1', 'z2', 'u2', 'z3', 'u3')}

        def seen(k, x):
            z[f'z{k}'] = z[f'z{k}'] + x.square().sum(0) / N
            z[f'u{k}'] = z[f'u{k}'] + x.sum(0) / N

        for b, a in enumerate(states[-1]):
            a = a.to(dev).float()
            x = a / net.rms(a) * L.n1
            seen(1, x)
            q, k, v, *more_ = net.split(x @ L.A, L)
            shapes.add(k, v)
            x = net.attend(q, k, v, *more_)
            seen(3, x)
            y = a + x @ L.O
            x = y / net.rms(y) * L.n2
            seen(2, x)
            idx, share = net.routes(x, L)
            routes.append(idx.to(torch.uint8).cpu())
            nxt.append(aside((y + mixture(x, L, idx, share)).bfloat16(), folder))
        S['routes', i], S['shape', i] = torch.cat(routes), shapes.get()
        S.update({(k, i): v for k, v in z.items()})
        states.append(nxt)
        for j, x in enumerate(extra):
            extra[j] = layer(net, L, x.float()).bfloat16()
        if i % 4 == 3:
            log(f'forward {i + 1}, {time.time() - start:.0f} s')
    head, last = last_product(files)
    gen = torch.Generator(dev).manual_seed(0)
    grads, wide, asked, second, nll = [], torch.zeros(len(head), device=dev), torch.zeros(len(head), device=dev), 0, 0.
    S['ids'], S['want'] = torch.cat([ids, more]).cpu(), torch.cat(states[-1] + [x.cpu() for x in extra])
    del extra
    for b, a in enumerate(states.pop()):
        a = a.to(dev).float()
        r = net.rms(a)
        h, w = a / r * last, counts[parts[b]].flatten()
        second = second + (h * w[:, None]).T @ h
        g = torch.empty_like(h)
        want = torch.cat([ids[parts[b]][:, 1:], ids[parts[b]][:, :1]], 1).flatten()
        for s in chunks(len(h), 2048):
            lp = (h[s] @ head.T).log_softmax(-1)
            nll -= (lp.gather(1, want[s, None])[:, 0] * w[s]).sum().item()
            p = lp.exp()
            wide += w[s] @ (p * (1 - p))
            asked += w[s] @ p
            g[s] = (p @ head - head[torch.multinomial(p, 1, generator=gen)[:, 0]]) * w[s, None].sqrt()
        t = g * last / r
        grads.append((t - a / (r * r) * (t * a).mean(-1, keepdim=True)).cpu())
    log(f'mean loss of the text {nll / N:.4f}')
    S['p'], S['head'], S['last'] = wide / N, second / N, last
    S['often'] = (torch.bincount(S['ids'].flatten(), minlength=len(head)).to(dev) / S['ids'].numel() + asked / N) / 2  # of the tokens that go in
    del head
    ins, outs = 0, 0
    for i, L in Loader(files, net, range(count - 1, -1, -1)):
        zero, E = lambda *s: torch.zeros(*s, device=dev), len(L.M)
        ga, go, gm, gd, gr = zero(L.A.shape[1]), zero(D), zero(E, L.M.shape[2]), zero(E, D), zero(1 if L.R is None else L.R.shape[1])
        uses, power, hid = zero(E), zero(E), zero(E, L.D.shape[1])
        harm, shape = [0, 0], S['shape', i]
        for b, a in enumerate(states.pop()):
            a = a.to(dev).float().requires_grad_()
            with torch.enable_grad():
                ya = a / net.rms(a) * L.n1 @ L.A
                kv = net.split(ya, L)
                yo = net.attend(*kv) @ L.O
                y = a + yo
                z = y / net.rms(y) * L.n2
                if L.R is None:
                    logits, idx, share = None, *net.routes(z, L)
                else:
                    logits = z @ L.R
                    idx, share = net.route(logits)
                inner, rows, out_ = [], groups(idx, E), torch.zeros_like(y)
                used = [e for e in range(E) if len(rows[e][0])]
                for e in used:
                    row, slot = rows[e]
                    ym = z[row] @ L.m(e)
                    inner.append(ym)
                    h = gated(ym)
                    hid[e] += h.detach().square().sum(0)
                    out_ = out_.index_add(0, row, h @ L.d(e) * share[row, slot, None])
                y2 = y + out_
            gx = grads[b].to(dev)
            want = [a, ya, yo, kv[1], kv[2]] + ([logits] if logits is not None else []) + inner
            got = torch.autograd.grad(y2, want, gx)
            grads[b] = got[0].cpu()
            ga += got[1].square().sum(0)
            go += got[2].square().sum(0)
            for j in 0, 1:
                most = (kv[1 + j].detach() / shape[j][:, None]).abs().amax(-1, keepdim=True)
                harm[j] = harm[j] + (got[3 + j] * most).square().sum((0, 2))
            k = 5
            if logits is not None:
                gr += got[5].square().sum(0)
                k = 6
            g2 = gx.square()
            for e, gy in zip(used, got[k:]):
                row, slot = rows[e]
                gm[e] += gy.square().sum(0)
                w = share[row, slot].detach().square()
                gd[e] += w @ g2[row]
                uses[e] += len(row)
                power[e] += w.sum()
            del got, inner, y2, out_, kv
        s = dict(ga=ga / N, go=go / N, gm=gm / N, gd=gd / N, gr=gr / N, uses=uses, power=power,
                 hid=hid / uses.clamp(min=1)[:, None], harm=[x / N for x in harm])
        S.update({(k, i): v for k, v in s.items()})
        moments = {k: S[k, i] for k in ('z1', 'u1', 'z2', 'u2', 'z3', 'u3')}
        S['value', i], S['hidden', i], x, y = orders(net, L, s | moments)
        ins, outs = ins + x, outs + y
        if i % 4 == 0:
            log(f'backward {i}, {time.time() - start:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
    S['emb'] = sum(g.to(dev).T @ g.to(dev) for g in grads) / N
    S['resid'] = nest(outs, ins, 32)
    cpu = lambda v: v.cpu() if torch.is_tensor(v) else [cpu(x) for x in v] if isinstance(v, list) else v
    torch.save({k: cpu(v) for k, v in S.items()}, out)


class Statistics:
    """The statistics in the order of the compressed file."""

    def __init__(self, S, net):
        self.S, self.net, self.resid = S, net, S['resid'].to(dev)

    def whole(self, k):
        """Second moments at the token tables."""
        return self.S[k].to(dev)[self.resid][:, self.resid]

    def layer(self, i):
        net, r = self.net, self.resid
        s = {k[0]: v.to(dev) if torch.is_tensor(v) else [x.to(dev) for x in v]
             for k, v in self.S.items() if isinstance(k, tuple) and k[1] == i and k[0] != 'routes'}
        v, h = s['value'], s['hidden']
        s['ga'] = s['ga'][places(net, v, len(s['ga']) > sum(net.cut[:3]))[0]]
        s['go'], s['gd'], s['hid'] = s['go'][r], s['gd'][:, r], s['hid'].gather(1, h)
        back = pairs(torch.arange(h.shape[1], device=dev)).argsort()
        s['gm'] = s['gm'].gather(1, back[pairs(h)])
        s['shape'][1], s['harm'][1] = s['shape'][1].gather(1, v), s['harm'][1].gather(1, v)
        return s


def widths(stats, count, bits, low=2):
    """Bits of the cache for every 4 dimensions [layers, G, 2, HD/4]: every extra bit goes where it lowers the expected
    divergence most. The error of a row is proportional to its largest entry. Returns them and the divergence."""
    harm = []
    for i in range(count):
        s = stats.layer(i)
        k, v = (h * u.square() / 6 for h, u in zip(s['harm'], s['shape']))  # of a dimension: this times 4^-bits
        k = k.unflatten(-1, (-1, 2, 16)).mean(-2, keepdim=True).expand(-1, -1, 2, -1).flatten(-3)
        harm.append(torch.stack([k, v], 1).unflatten(-1, (-1, 4)).sum(-1))
    harm = torch.stack(harm).double()
    gain = harm[..., None] * .75 * 4.**-torch.arange(low, 8, device=dev)  # of one bit more
    limit = gain.flatten().sort(descending=True)[0][min(int((bits - low) * harm.numel()), gain.numel() - 1)]
    out = low + (gain > limit).sum(-1)
    return out, (harm * 4.**-out).sum().item()


def cached(x, unit, bits):
    """Keys or values [batch, G, T, HD] as the cache returns them. unit [G, HD], bits [G, HD/4]."""
    bits = bits.repeat_interleave(4, 1).float()
    step = unit * 2.**(8 - bits)
    most = (x / (step * (2.**(bits - 1) - 1))[:, None]).abs().amax(-1, keepdim=True) + 1e-30
    step = step[:, None] * most
    return (x / step).round() * step


# -------------------------------------------------------------------------------------------------------- rounding
class Job(ctypes.Structure):
    _fields_ = [(x, ctypes.c_void_p) for x in ('W', 'U', 'a', 'c', 'q', 'err', 'kind')] + \
               [(x, ctypes.c_int) for x in ('E', 'k', 'n', 'first')] + [(x, ctypes.c_float) for x in ('lam', 'block')]


def kernel():
    so, src = f'{HERE}/libround.so', f'{HERE}/round.cu'
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        subprocess.run(['nvcc', '-O3', '-shared', '-Xcompiler', '-fPIC', '-o', so, src], check=True)
    return ctypes.CDLL(so)


ROWS, lib = 64, None


def settled(W, U, a, c, lam):
    """What `rounded` does, on a processor. No block is empty."""
    out, (E, k, n) = [], W.shape
    for w, u, x, y in zip(W, U, a.expand(E, k), c.expand(E, n)):
        w, u, y = (np.ascontiguousarray(z.numpy(), 'f') for z in (w / x[:, None], u / x, y / 4))
        q, kind = np.empty((k, n), 'i2'), np.empty((k // 4, n // 32), 'u1')
        library().zd_settle(w.ctypes.data, k, n, u.ctypes.data, y.ctypes.data, 3.83 * lam, 2, 13, 0, 2, q.ctypes.data, kind.ctypes.data)
        out.append((torch.from_numpy(q), torch.from_numpy(kind)))
    return tuple(torch.stack(x) for x in zip(*out))


@careful
def rounded(W, U, a, c, lam=.5, block=8.):
    """W [E, k, n] ~ q/4*a*c, see round.cu. U [E, k, k], a [E, k], c [E, n]. W is used up. Returns q and the formats."""
    if dev == 'cpu':
        return settled(W, U, a, c, lam)
    global lib
    lib = lib or kernel()
    E, k, n = W.shape
    assert k % 4 == 0 and n % 32 == 0 and W.is_contiguous() and U.is_contiguous()
    a, c = a.expand(E, k).contiguous(), c.expand(E, n).contiguous()
    q = torch.empty(E, k, n, dtype=torch.int16, device=dev)
    kind = torch.empty(E, k // 4, n // 32, dtype=torch.uint8, device=dev)
    err = torch.empty(E, ROWS, n, device=dev)
    for f in range(0, k, ROWS):
        job = Job(W.data_ptr(), U.data_ptr(), a.data_ptr(), c.data_ptr(), q.data_ptr(), err.data_ptr(), kind.data_ptr(),
                  E, k, n, f, lam, block)
        torch.cuda.synchronize() if f == 0 else None
        if lib.zg_round(ctypes.byref(job)):
            raise RuntimeError('round.cu failed')
        e = f + ROWS
        if e < k:
            W[:, e:].baddbmm_(U[:, f:e, e:].transpose(1, 2), err, alpha=-1)
    return q, kind


def valid(q, kind):
    """Which ones of the matrices are packed as the file needs it, without numbers at the end of the range [E]."""
    out = []
    order = torch.arange(32, device=dev)
    order = 4 * (order & 7) + (order >> 3)
    for v, b in zip(q, kind):
        k, n = v.shape
        b = b.repeat_interleave(4, 0)[:, :, None]
        z = v.view(k, n // 32, 32)[:, :, order]
        y = (torch.where(b >> 4 > 0, z // 3, z // 2) - 1) >> 1
        low = y & 1
        path = low.roll(1, 2) ^ low.roll(-2, 2) ^ low.roll(-3, 2)
        out.append((((y >> 1 & 1) == path) | (b == 0)).all() & (v.abs().max() < 16000))
    return torch.stack(out)


def size(kind, n):
    """Bits of the packed matrices: blocks, group numbers, counters and column scales."""
    b = (kind & 15).float()
    return ((b - 1).clamp(min=0) * 128 + (b > 0) * 8 + (b > 8) * 8).sum((1, 2)) + n * 32 + n / 32 * 256


@careful
def factor(C, damp):
    """Upper U with U'U = inv(C + damp*diag(C)). C [E, k, k] is used up."""
    s = C.diagonal(dim1=1, dim2=2)
    s = torch.maximum(s, 1e-5 * s.mean(1, keepdim=True) + 1e-20).sqrt()
    C /= s[:, :, None]
    C /= s[:, None, :]
    C.diagonal(dim1=1, dim2=2).add_(damp)
    L, info = torch.linalg.cholesky_ex(C.flip(1, 2))
    if info.any():
        D, more = C.flip(1, 2).double(), damp / 4
        L, info = torch.linalg.cholesky_ex(D)
        while info.any():  # the rounding errors of the sums themselves
            log(f'{int((info > 0).sum())} of {len(D)} matrices are not positive: {more:.3f} more damping')
            if not more < 10:
                raise ArithmeticError('the moments are not numbers')
            D.diagonal(dim1=1, dim2=2).add_(more)
            more *= 2
            L, info = torch.linalg.cholesky_ex(D)
        L = L.float()
        del D
    L = torch.linalg.solve_triangular(L, torch.eye(C.shape[1], device=dev).expand_as(L), upper=False)
    return (L.flip(1, 2) / s[:, None, :]).contiguous(), s


# -------------------------------------------------------------------------------------------------------- compress
class Sums:
    """Weighted second moments of inputs x and targets y. Their means are often larger than what varies: the sums are
    those of the distances from the means of the first inputs."""

    def __init__(self, k, n):
        self.xx, self.xy = torch.zeros(k, k, device=dev), torch.zeros(k, n, device=dev)
        self.x, self.y, self.w, self.w2 = torch.zeros(k, device=dev), torch.zeros(n, device=dev), 0., 0.
        self.x0 = self.y0 = None

    def add(self, x, y, w=None):
        if not len(x):
            return
        w = torch.ones(len(x), device=dev) if w is None else w
        if self.x0 is None:
            p = w / w.sum()
            self.x0, self.y0 = p @ x, p @ y
        x, y = x - self.x0, y - self.y0
        root = w.sqrt()[:, None]
        self.x += w @ x
        self.y += w @ y
        x *= root
        y *= root
        self.xx.addmm_(x.T, x)
        self.xy.addmm_(x.T, y)
        self.w += w.sum().item()
        self.w2 += w.square().sum().item()

    def moments(self):
        w = max(self.w, 1e-30)
        x, y = self.x / w, self.y / w
        xx, xy = self.xx / w - x[:, None] * x, self.xy / w - x[:, None] * y
        return (xx, xy, x, y) if self.x0 is None else (xx, xy, x + self.x0, y + self.y0)


@careful
def fit(xx, xy, W0, damp, pull):
    """Least squares towards the targets, with a pull to W0. All [E, ..]. Returns W, and U for the rounding."""
    U, s = factor(xx.clone(), pull)
    W = U.transpose(1, 2) @ (U @ (xy + pull * s.square()[:, :, None] * W0))
    return W, U if damp == pull else factor(xx.clone(), damp)[0]


def codes(x):
    """8-bit numbers with one range per row: whole numbers from -255 to 255, and the unit of every row."""
    low, high = x.amin(-1, keepdim=True).clamp(max=0), x.amax(-1, keepdim=True).clamp(min=0)
    unit = (high - low) / 255 + 1e-30
    zero = (-low / unit).round()
    return ((x / unit).round() + zero).clamp(0, 255) - zero, unit


class Matrix:
    """A rounded matrix or, for experts, a stack of them: weights are q/4 * a[input] * c[output], plus b."""

    def __init__(self, W, U, a, c, lam, fixed=False):
        """fixed: the scales of the inputs have to stay as they are."""
        large = W.abs()
        if fixed:
            c = torch.maximum(c, (large / a[:, :, None]).amax(1) / 3800)
        else:
            a = torch.maximum(a, (large / c[:, None]).amax(2) / 3800)
        del large
        a, c, first = a.expand(len(W), -1).clone(), c.expand(len(W), -1).clone(), W.clone()
        self.q, self.kind = rounded(W, U, a, c, lam)
        for _ in range(12):
            # The feedback of an extreme weight can lead others out of the range, and the sum of 8-bit inputs times
            # weights has to stay below 2^31.
            broken = ~valid(self.q, self.kind)
            wide = torch.stack([q.abs().sum(0) for q in self.q]) >= 2**31 // 255
            bad = (broken | wide.any(1)).nonzero().flatten()
            if not len(bad):
                break
            log(f'{len(bad)} of {len(W)} matrices need larger steps, {int(wide.sum())} columns are too long: weights up to '
                f'{(first[bad].abs() / a[bad][:, :, None] / c[bad][:, None]).amax():.0f} steps, '
                f'finite {bool(first[bad].isfinite().all())}, scales {a[bad].amin():.3g} {c[bad].amin():.3g}')
            (c if fixed else a)[broken] *= 2
            c[wide & ~broken[:, None]] *= 2
            self.q[bad], self.kind[bad] = rounded(first[bad], U[bad].contiguous(), a[bad], c[bad], lam)
        else:
            raise ArithmeticError('a matrix cannot be rounded')
        del first
        self.a = a[:1] if fixed else a  # [1 or E, k]
        self.c = c  # [E, n]
        self.bits = size(self.kind, W.shape[2])

    def scale(self, e):
        return self.a[e if len(self.a) > 1 else 0]

    def w(self, e=0):
        return self.q[e].float() * (.25 * self.scale(e))[:, None] * self.c[e]

    @careful
    def center(self, x, y, zero=None):
        """x, y: means of the inputs and of the targets, [E, ..]. zero: what is taken away from the inputs."""
        self.zero = x if zero is None else zero.expand_as(x)
        self.b = torch.stack([y[e] - (x[e] - self.zero[e]) @ self.w(e) for e in range(len(self.q))])
        return self

    def __call__(self, x, e=0):
        x, unit = codes((x - self.zero[e]) * self.scale(e))
        return x @ self.q[e].float() * (unit * .25 * self.c[e]) + self.b[e]

    def parts(self, e=0, unit=1.):
        """For the file: numbers, kinds, scales and biases of the columns, in units of the outputs."""
        f = lambda x: x.cpu().numpy()
        return f(self.q[e]), f(self.kind[e]), f(.25 * self.c[e] * unit), f(self.b[e] * unit)

    def saved(self):
        """For the tuning: the numbers, the scales of the columns, and the rest."""
        kind = torch.int8 if max(q.abs().max().item() for q in self.q) < 128 else torch.int16
        q = torch.stack([q.to(kind).cpu() for q in self.q])
        return dict(q=q, c=self.c.cpu(), a=self.a.cpu(), zero=self.zero.cpu(), b=self.b.cpu())


def equal(asked, least):
    """How much each expert of a layer counts, so that texts of every kind suffer the same. asked [kinds, experts]: the share of its tokens that ask for an
    expert. The errors that an expert may have are in inverse proportion to the result, so a kind suffers like the sum of asked / result. The plain
    mean of all samples would do that for the kind that most of them belong to: if nine tenths were talk, programs would suffer almost five times
    as much as talk (with the experts of gpt-oss-20b), and if seven kinds had the same share, still 1.6 times as much."""
    w = torch.full((len(asked), 1), 1 / len(asked), device=asked.device)
    for _ in range(100):
        count = (w * asked).sum(0).clamp(min=least)
        w = w * (asked / count).sum(1, keepdim=True)
        w /= w.sum()
    return count


class Report:
    def __init__(self):
        self.sums = {}

    def add(self, part, bits, weights):
        a = self.sums.setdefault(part, [0., 0])
        a[0] += float(bits)
        a[1] += weights

    def __str__(self):
        return ' '.join(f'{p} {a / b:.2f}' for p, (a, b) in self.sums.items())

    def total(self):
        return [sum(v[i] for p, v in self.sums.items() if '*' not in p) for i in (0, 1)]


class Table:
    """A token table W [tokens, D], rounded. C: second moments of what it is multiplied with, or of the gradient behind
    it. Tokens with a similar need for bits share a block."""

    def __init__(self, W, C, importance, o):
        n = len(W)
        assert n % 32 == 0
        U = factor(C[None].clone(), o.damp)[0]
        d = U[0].diagonal()
        self.order = ((W.square() / d.square()).sum(1) * importance).argsort()
        self.c = (.5 / importance.sqrt())[self.order]
        V = W[self.order].T.contiguous()
        # the sum of 8-bit inputs times weights has to stay below 2^31
        self.c = torch.maximum(self.c, (V.abs() / (o.table * d)[:, None]).sum(0) * (4 * 255 / 2**31 / .95))
        self.a = torch.maximum(o.table * d, (V.abs() / self.c).amax(1) / 3800)
        self.q, self.kind = rounded(V[None], U, self.a[None], self.c[None], o.lam)
        self.bits = size(self.kind, n).item()

    def table(self):
        """As it will be read [tokens, D]."""
        out = torch.empty(self.q.shape[2], self.q.shape[1], device=dev)
        out[self.order] = (self.q[0].float() * (.25 * self.a)[:, None] * self.c).T
        return out

    def parts(self):
        f = lambda x: x.cpu().numpy()
        return f(self.q[0]), f(self.kind[0]), f(.25 * self.c), f(self.order)


def tuned(b, up, change):
    """An expert (see large.expert) with other scales and biases for its columns."""
    if change is None:
        return b
    from zerodram.convert import halves
    b, w = np.frombuffer(b, 'u1').copy(), len(up)
    h, D = w // 2, len(change[2])
    head, first = b[:16].view('<f4'), 16 + 2 * h
    places = b[first:first + (w + D) // 32 * 4].view('<u4').astype('i8') * 16 - 128
    sides = b[places[:, None] + np.arange(128)].view('<f2').reshape(-1, 2, 32).astype('f4')
    for j, (s, c, add) in enumerate(((slice(0, w // 32), change[0], change[1] * up),
                                     (slice(w // 32, None), change[2], change[3]))):
        scale, unit = halves((sides[s, 0] * head[j]).ravel() * c)
        bias, base = halves((sides[s, 1] * head[2 + j]).ravel() + add)
        head[j], head[2 + j] = unit, base
        new = np.stack([scale.reshape(-1, 32), bias.reshape(-1, 32)], 1).astype('<f2')
        b[places[s, None] + np.arange(128)] = np.ascontiguousarray(new).view('u1').reshape(-1, 128)
    return b.tobytes()


class Output:
    """Keeps the compressed layers on the disk until all of them can be put into one file. copy: another folder that gets
    every finished file at once, for a computer that may go away."""

    def __init__(self, folder, copy=None):
        self.folder, self.other = folder, copy
        for f in filter(None, (folder, copy)):
            os.makedirs(f, exist_ok=True)
        self.pool = concurrent.futures.ThreadPoolExecutor(os.cpu_count())
        self.writer, self.sender = (concurrent.futures.ThreadPoolExecutor(1) for _ in 'ab')
        self.last, self.sent = self.writer.submit(lambda: None), []

    def send(self, *names):
        """Copies files that are complete. Goes on in the background."""
        if self.other:
            copy = lambda n: shutil.copyfile(f'{self.folder}/{n}', f'{self.other}/{n}')
            self.sent += [self.sender.submit(copy, n) for n in names]

    def finish(self):
        self.last.result()
        for x in self.sent:
            x.result()

    def layer(self, *a):
        """Goes on in the background."""
        self.last.result()
        self.last = self.writer.submit(self.write, *a)

    def write(self, i, record, experts):
        """experts: arguments of large.expert."""
        from zerodram.large import expert
        with open(f'{self.folder}/{i}.pickle', 'wb') as f:
            pickle.dump(record, f, 4)
        self.send(f'{i}.pickle')
        if not experts:
            return
        sizes = []
        with open(f'{self.folder}/{i}.experts', 'wb') as f:
            for b in self.pool.map(lambda x: expert(*x), experts):
                f.write(b)
                sizes.append(len(b))
        np.save(f'{self.folder}/{i}.npy', np.array(sizes))
        self.send(f'{i}.experts', f'{i}.npy')

    def join(self, o, text):
        """Writes the file. o.tuned: what tune.py has found. text: see Files."""
        from zerodram.large import write_large
        start, m = time.time(), pickle.load(open(f'{self.folder}/whole.pickle', 'rb'))
        count = len([x for x in os.listdir(self.folder) if x.endswith('.pickle')]) - 1
        layers = m['layers'] = [pickle.load(open(f'{self.folder}/{i}.pickle', 'rb')) for i in range(count)]
        if 'often' in layers[0]:
            m['often'] = np.stack([l['often'] for l in layers])
        new = {k: v.numpy() for k, v in torch.load(o.tuned).items()} if o.tuned else None
        note = dict(kind='large', source=o.name or os.path.basename(o.model), license=o.license, origin=o.origin,
                    changes='weights rounded and fitted anew', options=m['note'] | dict(tuned=bool(new)))
        if new:
            m['norm'], m['input'] = m['norm'] * new['last'], m['input'] * new['input']
            m['share'] = float(new['share'])
            for i, l in enumerate(layers):
                g = lambda k: new[f'{i}.{k}']
                for a, b in dict(n1='n1', n2='n2', ao='ao', nq='qn', nk='kn').items():
                    l[a] = l[a] * g(b)
                # the units of the biases of every matrix
                units = [('A', l['unit']), ('O', 1.)] + ([('R', 1.)] if m['top'] else [('M', l['up'][0]), ('D', 1.)])
                l['m'] = [(w, kind, scale * g(k + '.c')[0], bias + g(k + '.b')[0] * unit)
                          for (w, kind, scale, bias), (k, unit) in zip(l['m'], units)]

        def experts():
            for i, l in enumerate(layers):
                with open(f'{self.folder}/{i}.experts', 'rb') as f:
                    jobs = []
                    for e, n in enumerate(np.load(f'{self.folder}/{i}.npy')):
                        change = [new[f'{i}.{k}'][e] for k in ('M.c', 'M.b', 'D.c', 'D.b')] if new else None
                        jobs.append(self.pool.submit(tuned, f.read(n), l['up'][e], change))
                yield from (j.result() for j in jobs)

        section, number = text
        for k in 'table', 'first':
            if number is not None and m[k]:
                m[k] = *m[k][:3], number[m[k][3]]
        n = write_large(o.out, m, experts() if m['top'] else (), o.positions, section, {k: v for k, v in note.items() if v}, os.cpu_count())
        log(f'{o.out}: {n / 1e9:.3f} GB, {time.time() - start:.0f} s')


def compress(files, S, train, test, names, o):
    c = files.config
    T, count = train.shape[1], o.layers or c['num_hidden_layers']
    net = files.net(T)
    net.share = o.share
    S = Statistics(S, net)
    ids = torch.as_tensor(np.concatenate([train, test]), device=dev).long()
    N, Nt = ids.numel(), train.size
    kinds, kind = np.unique(['' for _ in train] if o.kinds is None else o.kinds, return_inverse=True)
    kind = torch.as_tensor(kind, device=dev)  # of every row
    out = Output(o.parts) if o.parts else None
    kept, saver = None, concurrent.futures.ThreadPoolExecutor(1)  # for the tuning: a file for every layer
    saving = saver.submit(lambda: None)
    if o.tune:
        os.makedirs(o.tune, exist_ok=True)
    rate, start, step = Report(), time.time(), o.step
    table, tied = files('model.embed_tokens.weight').float()[:, S.resid], 'lm_head.weight' not in files
    small = torch.bfloat16 if o.fast else torch.float32
    X = table[ids.flatten()].to(small)  # teacher X, student Y
    head, last = last_product(files)
    head, last = head[:, S.resid], last[S.resid]
    likely = S.S['p'].to(dev).clamp(min=0) + o.floor
    often = likely if tied or 'often' not in S.S else S.S['often'].to(dev) + o.floor
    first = Table(table, S.whole('emb') + S.whole('head') if tied else S.whole('emb'), often, o)
    rate.add('t', first.bits, table.numel())
    embedding = first.table()
    Y = embedding[ids.flatten()].to(small)
    embedding = embedding.bfloat16().cpu() if o.tune else None
    second = first
    if not tied:
        second = Table(head, S.whole('head'), likely, o)
        rate.add('h', second.bits, table.numel())
    log(f'token tables: {rate}')
    ends = (head.cpu(), last), (second.table().cpu(), last)
    if out:
        f = lambda x: x.cpu().numpy()
        whole = dict(kv=net.G, heads=net.H, head=net.HD, hidden=0, speed=net.speed, eps=net.eps,
                     top=net.top if net.E else 0, count=net.E, share=o.share if net.E else 0, norm=f(last * second.a),
                     input=f(first.a), table=second.parts(), first=None if tied else first.parts()) | net.more
    del table, head, first, second
    bits, loss = widths(S, count, o.cache)
    log(f'cache: {bits.float().mean().item():.2f} bits, expected divergence {loss:.4f}')
    CH, PART = chunks(Nt, 16 * T) + [slice(Nt + t.start, Nt + t.stop) for t in chunks(N - Nt, 16 * T)], 1 << 15
    unit = lambda imp: .5 / imp.sqrt()

    # An interrupted run goes on from the states that it has kept, if nothing else has changed since then.
    begin, same = 0, {k: v for k, v in vars(o).items() if isinstance(v, (int, float)) and k != 'every'}
    same |= {k: os.stat(k).st_mtime_ns for k in (o.data, o.statistics)}
    if o.states and os.path.exists(o.states):
        old = torch.load(o.states, mmap=True)
        if old['same'] == same:
            begin, rate.sums = old['layer'], old['sums']
            X.copy_(old['X'])
            Y.copy_(old['Y'])
            log(f'goes on with layer {begin}')
        del old

    for i, L in Loader(files, net, range(begin, count)):
        tick = time.time()
        if dev == 'cuda':
            torch.cuda.reset_peak_memory_stats()
        s = S.layer(i)
        L.reorder(net, S.resid, s['value'], s['hidden'])
        width, E = bits[i], len(L.M)

        def norm(x, n):
            x = x.float()
            return x / net.rms(x) * n

        def product(part, m, W0, imp):
            xx, xy, mx, my = m.moments()
            W, U = fit(xx[None], xy[None], W0[None], o.damp, o.pull if part == 'o' else o.damp)
            p = Matrix(W, U, o.dense * step * U.diagonal(dim1=1, dim2=2), unit(imp)[None], o.lam)
            rate.add(part, p.bits.sum(), W0.numel())
            return p.center(mx[None], my[None])

        def attention(y):
            """The student's: its keys and values come from the compressed cache."""
            q, k, v, *more = net.split(y, L)
            k, v = (cached(x, u, width[:, j]) for j, (x, u) in enumerate(zip((k, v), s['shape'])))
            return net.attend(q, k, v, *more)

        # queries, keys, values
        m = Sums(*L.A.shape)
        for t in CH:
            if t.start < Nt:
                m.add(norm(Y[t], L.n1), norm(X[t], L.n1) @ L.A)
        fa = product('a', m, L.A, fisher(s['ga']))
        # the output of the attention: towards the residual stream of the teacher
        m = Sums(*L.O.shape)
        for t in CH:
            hx = net.attention(norm(X[t], L.n1) @ L.A, L) @ L.O
            x, y = X[t].float(), Y[t].float()
            if t.start < Nt:
                r = (x + hx).square().mean(1)
                m.add(attention(fa(norm(y, L.n1))), hx + o.correct * (x - y), r.mean() / r)
            X[t] = (x + hx).to(small)  # not before: without --fast x is a part of X
        fo = product('o', m, L.O, fisher(s['go']))
        for t in CH:
            Y[t] = (Y[t].float() + fo(attention(fa(norm(Y[t], L.n1))))).to(small)
        if out:
            unit_k, unit_v = (x / 127 for x in s['shape'])
            all_k, all_v = (x.repeat_interleave(net.H // net.G, 0).flatten() for x in (unit_k, unit_v))
            units = torch.ones(L.A.shape[1], device=dev)  # of the columns
            units[sum(net.cut[:2]):sum(net.cut[:3])] = 1 / unit_v.flatten()
            if L.qn is None:
                units[:sum(net.cut[:2])] = torch.cat([all_k, 1 / unit_k.flatten()])
            record = dict(m=[fa.parts(unit=units), fo.parts()], n1=f(L.n1 * fa.a[0]), z1=f(fa.zero[0] * fa.a[0]), ao=f(fo.a[0] * all_v),
                          zo=f(fo.zero[0] * fo.a[0]), cache=f(width.view(net.G, -1, 16)), unit=f(units),
                          **({} if L.qn is None else dict(nq=f(L.qn * unit_k), nk=f(L.kn / unit_k))))
        if o.tune:
            kept = dict(A=fa.saved(), O=fo.saved(), qn=L.qn.cpu(), kn=L.kn.cpu(), n1=L.n1.cpu(), n2=L.n2.cpu(),
                        bits=width.cpu(), shape=[x.cpu() for x in s['shape']])
        del m, fa, fo
        # what the experts receive
        rx, ry = (torch.cat([net.rms(x[t].float()) for t in CH]) for x in (X, Y))
        zx = lambda t: X[t].float() / rx[t] * L.n2
        zy = lambda t: Y[t].float() / ry[t] * L.n2
        m = Sums(net.D, 1)
        for t in CH:
            if t.start < Nt:
                z = zy(t)
                m.add(z, z[:, :1])
        base, _, mean, _ = m.moments()
        common = step * factor(base[None].clone(), o.damp)[0].diagonal(dim1=1, dim2=2)  # scales for all experts
        if L.R is not None:
            m = Sums(*L.R.shape)
            for t in CH:
                if t.start < Nt:
                    m.add(zy(t), zx(t) @ L.R)
            xx, xy, mx, my = m.moments()
            W, U = fit(xx[None], xy[None], L.R[None], o.damp, o.damp)
            fr = Matrix(W, U, common, o.router * unit(fisher(s['gr']))[None], o.lam, True).center(mx[None], my[None])
            rate.add('r', fr.bits.sum(), L.R.numel())
            idx, share = net.student(torch.cat([fr(zy(t)) for t in CH]))
            asked = (share > 0).float().sum(1).mean().item()
            ix, sx = net.route(torch.cat([zx(t) @ L.R for t in CH]))
            agree = (idx[Nt:, :, None] == ix[Nt:, None]).any(2).float().mean().item()
        else:
            idx, share = net.routes(ry, L)
            ix, sx, agree, asked = idx, share, 1., 1.
        rows, trows = groups(idx, E), groups(ix, E)
        uses = torch.stack([torch.bincount(kind[r[r < Nt] // T], minlength=len(kinds)) for r, _ in rows], 1).float()
        often = equal(uses / (T * torch.bincount(kind, minlength=len(kinds))[:, None]), 1 / Nt)
        uses = uses.sum(0)
        # importance of the columns: given that the expert is used, times how often that is
        h, w = L.D.shape[1], L.M.shape[2]
        PART = min(1 << 15, (1 << 27) // w)
        ns, power = s['uses'], s['power']
        gm = s['gm'] * S.S['N']
        x = gm.view(E, -1, 2, 16)
        typical = (x.sum((0, 1, 3)) / ns.sum() / h)[None, :, None].expand(h // 16, 2, 16).flatten()
        cm = unit(fisher((gm + 64 * typical) / (ns[:, None] + 64)) * often[:, None])
        per = torch.where(ns > 0, power / ns.clamp(min=1), power.sum() / ns.sum())
        cd = unit(fisher(s['gd'].sum(0) / power.sum() * S.S['N']) * (per * often)[:, None])
        del gm, x
        # one pass over the experts of the teacher: outputs, and what is left when the student's routes are used
        want, left = torch.zeros_like(X), Y.neg()
        parts = chunks(E, o.group)
        ms = []

        def experts_in(part):
            """Moments for the gates of some experts."""
            sums = []
            for e in range(part.start, part.stop):
                M, D = L.m(e), L.d(e)
                row, slot = rows[e]
                m = Sums(net.D, w)
                for t in chunks(len(row), PART):
                    r, g = row[t], share[row[t], slot[t]]
                    y = zx(r) @ M
                    left.index_add_(0, r, (gated(y) @ D * -g[:, None]).to(small))
                    k = r < Nt
                    m.add(zy(r[k]), y[k], g[k].square())
                row, slot = trows[e]
                for t in chunks(len(row), PART):
                    want.index_add_(0, row[t], (gated(zx(row[t]) @ M) @ D * sx[row[t], slot[t], None]).to(small))
                a, b, mu, my = m.moments()
                ne = m.w**2 / max(m.w2, 1e-30)
                n0 = o.prior if L.R is not None else 0  # as if n0 more usual tokens agreed with the teacher
                a, b = (ne * a + n0 * base) / (ne + n0), (ne * b + n0 * base @ M) / (ne + n0)
                if ne < 1:
                    mu, my = mean, mean @ M
                sums.append((a, b, mu, my))
            return [torch.stack(v) for v in zip(*sums)]

        for part in parts:
            xx, xy, mx, my = experts_in(part)
            W, U = fit(xx, xy, L.M[part].float(), o.damp, o.damp)
            ms.append(Matrix(W, U, common, cm[part], o.lam, True).center(mx, my, mean[None]))
            del W, U, xx, xy
        x = torch.cat([m.bits for m in ms])
        rate.add('m', x.sum(), L.M.numel())
        rate.add('m*', (x * uses).sum() / uses.sum(), net.D * w)
        for t in CH:
            x = share[t].square().sum(1, keepdim=True)
            left[t] = ((left[t].float() + X[t] + want[t]) * o.correct / x).to(small)
        if o.tune:
            kept['M'] = [m.saved() for m in ms]
            kept['D'] = []
            if L.R is not None:
                kept['R'] = fr.saved()
        # the outputs of the experts: towards the teacher's expert and a share of the error that is left. An error counts
        # in relation to the state that the next layers get: some layers give a few tokens enormous outputs
        got_, db, blobs, ups = torch.zeros_like(Y), [], [], []
        weight = torch.cat([1 / (X[t].float() + want[t]).square().mean(1) for t in CH])
        weight /= weight[:Nt].mean()
        for part, mm in zip(parts, ms):
            got, hs = [], []
            # The activations are kept for the second use, but not those of an ordinary layer, or of experts that nearly every token takes.
            keeps = L.R is not None and sum(len(rows[e][0]) for e in range(part.start, part.stop)) * w < 1 << 29
            for e in range(part.start, part.stop):
                row, slot = rows[e]
                M, D = L.m(e), L.d(e)
                m = Sums(h, h + net.D)
                hs.append([])
                for t in chunks(len(row), PART):
                    r, g = row[t], share[row[t], slot[t]]
                    v, k = mm(zy(r), e - part.start), r < Nt
                    y, v = zx(r[k]) @ M, gated(v)
                    hs[-1].append(v if keeps else None)
                    r, g, v = r[k], g[k], v[k]
                    m.add(v, torch.cat([gated(y), left[r] * g[:, None]], 1), g.square() * weight[r])
                a, b, mu, my = m.moments()
                b, my = b[:, :h] @ D + b[:, h:], my[:h] @ D + my[h:]
                ne = m.w**2 / max(m.w2, 1e-30)
                n0 = o.prior / 4 if L.R is not None else 0
                dia = torch.diag(s['hid'][e] + 1e-12)
                got.append(((ne * a + n0 * dia) / (ne + n0), (ne * b + n0 * dia @ D) / (ne + n0), mu, my))
            xx, xy, mx, my = [torch.stack(v) for v in zip(*got)]
            W, U = fit(xx, xy, L.D[part].float(), o.damp, o.pull)
            p = Matrix(W, U, step * U.diagonal(dim1=1, dim2=2), cd[part], o.lam).center(mx, my)
            db.append(p.bits)
            if o.tune:
                kept['D'].append(p.saved())
            for e in range(part.start, part.stop):
                row, slot = rows[e]
                j = e - part.start
                for t, v in zip(chunks(len(row), PART), hs[j]):
                    r, g = row[t], share[row[t], slot[t]]
                    v = gated(mm(zy(r), j)) if v is None else v
                    got_.index_add_(0, r, (p(v, j) * g[:, None]).to(small))
                if out:
                    up = torch.ones(w, device=dev).view(-1, 2, 16)
                    up[:, 1] = p.a[j].view(-1, 16)  # the scales of the hidden units go into one of their two factors
                    ups.append(f(up.flatten()))
                    blobs.append((mm.parts(j, up.flatten()), p.parts(j), f(p.zero[j] * p.a[j])))
            del W, U, xx, xy, p, hs
        x = torch.cat(db)
        rate.add('d', x.sum(), L.D.numel())
        rate.add('d*', (x * uses).sum() / uses.sum(), h * net.D)
        for t in CH:
            X[t] = (X[t].float() + want[t]).to(small)
            Y[t] = (Y[t].float() + got_[t]).to(small)
        if out:
            whole['hidden'] = h
            record.update(n2=f(L.n2 * common[0]), z2=f(mean * common[0]), up=np.stack(ups))
            if L.R is not None:
                record['m'].append(fr.parts())
                record['often'] = f(s['uses'] / S.S['N'])
            out.layer(i, *net.packed(L, record, blobs))
        if o.tune:
            saving.result()
            saving = saver.submit(torch.save, kept, f'{o.tune}/{i}.pt')
            kept = None
        del want, got_, left, ms, rows, trows, base, blobs, weight
        if i % o.every == 0 or i + 1 == count:
            d = torch.cat([(Y[t].float() - X[t].float()).square().sum(1) / X[t].float().square().sum(1) for t in CH])
            d = d.view(-1, T).mean(1)
            d, new = d[:len(train)], d[len(train):]
            asks = torch.tensor([x == 'mmlu' for x in names], device=dev)
            log(f'layer {i}: {rate} | error {d.mean():.4f} new text {new[~asks].mean():.4f} exam '
                f'{new[asks].mean():.4f} same experts {agree:.3f} | '
                f'{asked:.2f} per token | {time.time() - tick:.1f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
        if o.states and (i + 1) % o.every == 0 and i + 1 < count:
            if out:
                out.last.result()  # all layers before are on the disk
            torch.save(dict(same=same, layer=i + 1, sums=rate.sums, X=X.cpu(), Y=Y.cpu()), o.states + '.part')
            os.replace(o.states + '.part', o.states)
    bits, weights = rate.total()
    log(f'{bits / 8e9:.3f} GB for {weights / 1e9:.2f} billion weights, {bits / weights:.3f} bits for each, '
        f'{time.time() - start:.0f} s')
    if count == c['num_hidden_layers']:
        both = [[x.to(dev) for x in h] for h in ends]
        compare(*both, net, X[Nt:], Y[Nt:], ids.flatten()[Nt:], names, o.own)
        if o.keep:
            torch.save(dict(states=Y[Nt:].float().cpu(), want=X[Nt:].float().cpu(), resid=S.resid.cpu(), test=test,
                            names=names), o.keep)
        if o.tune:
            # the texts for the tuning are those of the statistics: the fits have not seen them
            fresh, want = S.S['ids'], S.S['want'][:, S.resid.cpu()]
            state = dict(share=o.share, layers=count, first=embedding, ends=ends, Nt=fresh.numel(), names=names,
                         ids=torch.cat([fresh, ids[len(train):].cpu()]),
                         want=torch.cat([want, X[Nt:].bfloat16().cpu()]), resid=S.resid.cpu())
            del X, Y
            saving.result()
            torch.save(state, f'{o.tune}/rest.pt')
            log(f'{o.tune}: {sum(e.stat().st_size for e in os.scandir(o.tune)) / 1e9:.2f} GB')
    if out:
        whole['note'] = {k: v for k, v in vars(o).items() if k in ('step', 'dense', 'table', 'share', 'cache', 'rows')}
        pickle.dump(whole, open(f'{o.parts}/whole.pickle', 'wb'), 4)
        out.last.result()
        log(f'{o.parts} is complete')


def last_product(files):
    return (files('lm_head.weight' if 'lm_head.weight' in files else 'model.embed_tokens.weight').float(),
            files('model.norm.weight').float())


EXAM = 16141, 25, (362, 425, 356, 422)  # "Answer", ":", " A" to " D" for the tokenizer of Qwen


@careful
def compare(first, second, net, X, Y, ids, names, own=None):
    """Distance between the answers of two networks from their last hidden states X and Y. first, second: table and
    norm. Without Y second is a function that gives the scores for the text with a number. own [texts, T]: only the answers count that come before a token
    that the model itself writes."""
    (head, last), T = first, net.T
    sums, right, letters = {}, [], torch.tensor(EXAM[2], device=ids.device)
    for r, name in enumerate(names):
        s = slice(r * T, (r + 1) * T)
        p = (X[s] / net.rms(X[s]) * last @ head.T).log_softmax(-1)
        q = (second(r) if Y is None else Y[s] / net.rms(Y[s]) * second[1] @ second[0].T).log_softmax(-1)
        at = torch.arange(T - 1, device=ids.device) if own is None else torch.as_tensor(np.flatnonzero(own[r][1:]), device=ids.device)
        want, a, b = ids[s][1:][at, None], p[at], q[at]
        v = [(a.exp() * (a - b)).sum(), -a.gather(1, want).sum(), -b.gather(1, want).sum(), (a.argmax(-1) == b.argmax(-1)).sum()]
        sums.setdefault(name, []).append([float(x) for x in v] + [len(at)])
        if name == 'mmlu':
            t = ids[s]
            at = 1 + ((t[:-2] == EXAM[0]) & (t[1:-1] == EXAM[1]) & torch.isin(t[2:], letters)).nonzero()[:, 0]
            right += [[(letters[x[i, letters].argmax()] == t[i + 1]).item() for x in (p, q)] for i in at.tolist()]
    sums['all'] = [x for n, v in sums.items() if n != 'mmlu' for x in v]
    for name, v in sums.items():
        *v, n = np.sum(v, 0)
        kl, a, b, same = np.array(v) / max(1, n)
        log(f'  {name:6s} KL {kl:.4f}  loss {a:.4f} -> {b:.4f}  same first choice {same:.3f}')
    if right:
        a, b = np.mean(right, 0)
        log(f'  mmlu   right answers {a:.3f} -> {b:.3f} of {len(right)} questions')


def engine(path, test, skip, number=None):
    """What the engine answers with a weight file: a function that gives the scores for the test text with a number. number: those that
    the tokens have in the file, if they are other ones."""
    try:
        m = zd.Model(path, gpu=0, skip=skip)
    except zd.Error:
        m = zd.Model(path, skip=skip)
    log(f'{path}: {m.stats()["file"] / 1e9:.2f} GB, {m.tier}')
    table = m.scores(np.eye(m.dim, dtype='f'))  # a score is linear in the state
    if number is not None:
        test, table = number[test], table[:, number]
    table = torch.as_tensor(table, device=dev)

    def scores(row):
        with m.session(test.shape[1]) as s:
            states = [zd.run([(s, test[row, a:a + 256])])[0] for a in range(0, test.shape[1], 256)]
        return torch.as_tensor(np.concatenate(states), device=dev) @ table
    return scores


def evaluate(files, other, test, names, skip=0, own=None):
    """Runs the original and something else over the test texts: other weights, or the engine with a weight file."""
    c, T = files.config, test.shape[1]
    net, n, start = files.net(T), c['num_hidden_layers'], time.time()
    ids, file = torch.as_tensor(test, device=dev).long().flatten(), isinstance(other, str)
    sources = [files] if file else [files, other]
    states = [f('model.embed_tokens.weight', 'cpu')[ids.cpu()].to(dev).float() for f in sources]
    for loaded in zip(*(Loader(f, net, range(n)) for f in sources)):
        if loaded[0][0] % 12 == 0:
            log(f'layer {loaded[0][0]}')
        for Z, (_, W) in zip(states, loaded):
            for s in chunks(len(Z), 8 * T):
                Z[s] = layer(net, W, Z[s])
    log(f'{time.time() - start:.0f} s')
    compare(last_product(files), engine(other, test, skip, files.text()[1]) if file else last_product(other), net, states[0],
            None if file else states[1], ids, names, own)


def main(kind=Files, description=__doc__, **defaults):
    """kind: how the original is read. defaults: other ones for the options."""
    p = argparse.ArgumentParser(description=description.split('\n')[0],
                                formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('what', choices=['statistics', 'run', 'join', 'compare'])
    p.add_argument('model', help='folder of the original')
    p.add_argument('--data', help='texts of texts.py')
    p.add_argument('--statistics', help='file of the statistics')
    p.add_argument('--rows', type=int, default=2048, help='sample texts, a multiple of 16')
    p.add_argument('--length', type=int, default=1024, help='tokens of a text')
    p.add_argument('--more', type=int, default=2048, help='statistics: texts for the tuning, those before the others')
    p.add_argument('--layers', type=int, default=0, help='stop after so many layers')
    p.add_argument('--step', type=float, default=3.2e-6, help='harm that a rounding may do. Less makes a larger file')
    p.add_argument('--dense', type=float, default=1.5, help='times the step for the weights that every token needs')
    p.add_argument('--table', type=float, default=5e-6, help='step of the token tables')
    p.add_argument('--floor', type=float, default=4e-6, help='least importance of a token')
    p.add_argument('--router', type=float, default=.125, help='times the step for the outputs of the router')
    p.add_argument('--share', type=float, default=.07, help='experts with a smaller share are left out')
    p.add_argument('--cache', type=float, default=6.5, help='bits per number of the conversations')
    p.add_argument('--lam', type=float, default=.5, help='price of a bit in steps^2')
    p.add_argument('--damp', type=float, default=.1, help='pull to the original weights, and noise on the inputs')
    p.add_argument('--pull', type=float, default=.3, help='the same for what goes into the residual stream')
    p.add_argument('--prior', type=float, default=1024, help='usual tokens that count for every expert, too')
    p.add_argument('--correct', type=float, default=1, help='share of the earlier errors that a layer corrects')
    p.add_argument('--group', type=int, default=16, help='experts at the same time')
    p.add_argument('--fast', action='store_true', help='states with 16 bits, products of numbers with 11 bits')
    p.add_argument('--tests', type=int, default=4, help='texts of every kind for the test')
    p.add_argument('--after', type=int, default=0, help='compare: not the first texts of every kind')
    p.add_argument('--exam', type=int, default=96, help='texts with exam questions for the test')
    p.add_argument('--every', type=int, default=6, help='layers between tests, and between the states that are kept')
    p.add_argument('--states', help='run: file for the states between two layers. The same command goes on from there after an interruption')
    p.add_argument('--parts', help='folder for finished layers')
    p.add_argument('--tune', help='folder for what tune.py needs')
    p.add_argument('--keep', help='file for the last states of the test texts, see check.py')
    p.add_argument('--tuned', help='join: what tune.py has found')
    p.add_argument('--out', help='join: the weight file')
    p.add_argument('--positions', type=int, default=32768, help='join: longest conversation')
    p.add_argument('--name', help='join: name of the original, for the file')
    p.add_argument('--license', help='join: its licence')
    p.add_argument('--origin', help='join: where it comes from')
    p.add_argument('--gguf', help='compare: a GGUF file or its parts')
    p.add_argument('--file', help='compare: a weight file, for the engine')
    p.add_argument('--skip', type=float, default=0, help='compare: the engine leaves out experts with a smaller share')
    p.set_defaults(**defaults)
    o = p.parse_args()
    torch.backends.cuda.matmul.allow_tf32 = o.fast
    files = kind(o.model)
    if o.what == 'join':
        return Output(o.parts).join(o, files.text())
    data = np.load(o.data)
    if o.what == 'statistics':
        rows = data['train'][:, :o.length]
        return statistics(files, rows[-o.rows:], o.statistics, o.layers, rows[-o.rows - o.more:-o.rows], 0,
                          data['own'][-o.rows:, :o.length] if 'own' in data else None)
    names = data['names']
    pick = [i for i, x in enumerate(names) if (0 if x == 'mmlu' else o.after) <= list(names[:i]).count(x)
            < (o.exam if x == 'mmlu' else o.after + o.tests)]
    test, names, o.own = data['test'][pick, :o.length], names[pick], data['own_test'][pick, :o.length] if 'own_test' in data else None
    if o.what == 'compare' and o.file:
        return evaluate(files, o.file, test, names, o.skip, o.own)
    if o.what == 'compare':
        g = Gguf(o.gguf.split(','), files.config)
        log(f'{o.gguf}: {g.size() / 1e9:.2f} GB')
        return evaluate(files, g, test, names, 0, o.own)
    o.rows = min(o.rows, len(data['train'])) // 16 * 16
    log(' '.join(f'{k}={v}' for k, v in vars(o).items() if k != 'own'))
    o.kinds = data['kinds'][:o.rows] if 'kinds' in data else None
    compress(files, torch.load(o.statistics, mmap=True), data['train'][:o.rows, :o.length], test, names, o)


if __name__ == '__main__':
    main()
