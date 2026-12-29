"""Compresses Muse Glimmer 1.5, a model with 28 billion weights, on a small graphics card. 15 GB of its memory, 12 GB of main memory and 50 GB of disk
are enough: the original, 60 GB, is read from the internet layer by layer and not kept. If there is room for it, ORIGINAL=FOLDER keeps it there.

    glimmer.py statistics MODEL --data TEXTS.npz --statistics FILE.pt       how strongly the answers react to every output of every matrix
    glimmer.py measure MODEL --data TEXTS.npz --statistics FILE.pt --out BETTER.pt     and what really happens if a part of the model is rounded
    glimmer.py run MODEL --data TEXTS.npz --statistics BETTER.pt --parts FOLDER --size 8.7
    glimmer.py join MODEL --parts FOLDER --out FILE.zdram

A run that was interrupted goes on from the last layers that it has kept in FOLDER, see --every, if it is started again.

MODEL: a folder with the files of the original, or their place on huggingface.co. TEXTS: see glimmer_texts.py.

The method is that of compress.py, with three differences. The layers of this model bring what they return to a fixed length, so only its direction
counts: every token is weighed by the length that its vector has before, and afterwards the factors c1 and c2 are fitted again. All steps are the same
in the whole model, and chosen so that the file gets the size that was asked for. And the large products are computed in half precision, which small
cards are fast at: the rows are scaled before, and the whole numbers of the engine's products are exact in it."""
import argparse
import copy
import http.client
import json
import math
import os
import pickle
import struct
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault('PYTORCH_CUDA_ALLOC_CONF', 'expandable_segments:True')
os.environ.setdefault('PYTORCH_ALLOC_CONF', 'expandable_segments:True')
import numpy as np
import torch

from compress import (Matrix, Net, Shapes, Statistics, cached, chunks, codes, dev, fisher, gated, level, log, nest, pairs, rounded, size, spread, valid,
                      weights, widths)
from muse import LAYER, MATRICES, NORMS, TOP, shape
from zerodram.large import CLOSED, GATED, ready, write_large

torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction = False
KINDS = dict(BF16=torch.bfloat16, F32=torch.float32)
HALF = torch.float16 if dev == 'cuda' else torch.float32  # ordinary processors are slow with half precision
PART = 4096  # rows of hidden units at the same time
HEAD, WORDS = 'lm_head.weight', TOP + 'embed_tokens.weight'


# ---------------------------------------------------------------------------------------------------------------------------------- weights
class Source:
    """Reads the weights of the original from a folder or from huggingface.co."""
    PIECE = 1 << 25

    def __init__(self, name):
        self.folder, self.pool = Path(name) if Path(name).is_dir() else None, ThreadPoolExecutor(8)
        self.near = Path(os.environ['ORIGINAL']) if os.environ.get('ORIGINAL') and not self.folder else None  # a folder for all tensors that were read
        if self.folder:
            files = [x.name for x in self.folder.iterdir()]
        else:
            self.base = 'https://huggingface.co/api/models/'
            info = json.loads(self.read(name))
            self.base, files = f'https://huggingface.co/{name}/resolve/{info["sha"]}/', [x['rfilename'] for x in info['siblings']]
        self.config, self.at = json.loads(self.read('config.json')), {}
        for f in sorted(x for x in files if x.endswith('.safetensors')):
            n, = struct.unpack('<Q', self.read(f, 0, 8))
            for k, x in json.loads(self.read(f, 8, 8 + n)).items():
                if k != '__metadata__':
                    self.at[k] = f, *(8 + n + a for a in x['data_offsets']), x['shape'], x['dtype']

    def read(self, file, a=0, b=None):
        """Bytes a to b-1 of a file, or all of them."""
        if self.folder:
            with open(self.folder / file, 'rb') as f:
                f.seek(a)
                return f.read(-1 if b is None else b - a)
        for wait in 1, 2, 4, 8, 16, 32, 64, 0:
            try:
                asked = urllib.request.Request(self.base + file, headers={} if b is None else {'Range': f'bytes={a}-{b - 1}'})
                with urllib.request.urlopen(asked, timeout=60) as f:
                    data = f.read()
                if b is None or len(data) == b - a:
                    return data
                raise OSError(f'{len(data)} bytes instead of {b - a}')
            except (OSError, http.client.HTTPException) as e:
                if not wait:
                    raise
                log(f'{file}: {e}, again in {wait} s')
                time.sleep(wait)

    def __call__(self, name):
        """A tensor in main memory, with the numbers of the file."""
        f, a, b, shape, kind = self.at[name]
        if self.near and (self.near / name).exists():
            return torch.from_numpy(np.fromfile(self.near / name, 'u1')).view(KINDS[kind]).reshape(shape)
        out = np.empty(b - a, 'u1')

        def piece(i):
            j = min(b, i + self.PIECE)
            out[i - a:j - a] = np.frombuffer(self.read(f, i, j), 'u1')
        list(self.pool.map(piece, range(a, b, self.PIECE)))
        if self.near:
            self.near.mkdir(parents=True, exist_ok=True)
            out.tofile(self.near / (name + '.part'))
            (self.near / (name + '.part')).rename(self.near / name)
        return torch.from_numpy(out).view(KINDS[kind]).reshape(shape)


class Layer:
    """Matrices are [inputs, outputs], in half precision and in the order of the file. A: queries, keys, values and gates. O: what follows the heads.
    M: 16 gates of hidden units, 16 of what they multiply, and so on. D: what follows them."""

    def __init__(self, source, i):
        self.raw = {k: source(f'{LAYER}{i}.{n}.weight') for k, n in MATRICES.items()}
        self.norm = {k: 1 + source(f'{LAYER}{i}.{n}.weight').float() for k, n in NORMS.items()}
        self.turns = bool(source.config['text_config']['layer_rope_theta'][i])

    def cuda(self, net):
        take = lambda k: self.raw.pop(k).to(dev).to(HALF)
        turned = lambda n: (torch.arange(n, device=dev)[:, None] * net.HD + net.fast).flatten()
        self.A = torch.cat([take('q')[turned(net.H)], take('k')[turned(net.G)], take('v'), take('gate')]).T.contiguous()
        self.O = take('o').T.contiguous()
        M = torch.cat([take('g'), take('u')])
        self.M = M[pairs(torch.arange(len(M) // 2, device=dev))].T.contiguous()
        del M
        self.D = take('d').T.contiguous()
        for k, v in self.norm.items():
            setattr(self, k, v.to(dev))
        return self

    def reorder(self, net, resid, value, hidden):
        """New numbers for the dimensions of the residual stream [D], of the values [G, HD] and of the hidden units [h]."""
        values, heads = net.places(value)
        self.A, self.O = self.A[resid][:, values], self.O[heads][:, resid]
        back = pairs(torch.arange(len(hidden), device=dev)).argsort()  # where a column is now
        self.M, self.D = self.M[resid][:, back[pairs(hidden)]], self.D[hidden][:, resid]
        for k in NORMS:
            setattr(self, k, getattr(self, k)[resid])


def load(source, net, order):
    """Layers in some order. The next one is read ahead."""
    order = list(order)
    with ThreadPoolExecutor(1) as pool:
        wait = pool.submit(Layer, source, order[0])
        for k, i in enumerate(order):
            layer = wait.result()
            wait = pool.submit(Layer, source, order[k + 1]) if k + 1 < len(order) else None
            yield i, layer.cuda(net)
            del layer


# -------------------------------------------------------------------------------------------------------------------------------------- net
def scaled(x, W):
    """x [rows, inputs] times W, which has half precision. Every row is brought to the usual size before."""
    r = x.square().mean(-1, keepdim=True).sqrt() + 1e-30
    return ((x / r).to(HALF) @ W).float() * r


class Times(torch.autograd.Function):
    """The same with a gradient for x, computed in the same way."""

    @staticmethod
    def forward(ctx, x, W):
        ctx.W = W
        return scaled(x, W)

    @staticmethod
    def backward(ctx, g):
        return scaled(g, ctx.W.T), None


times = Times.apply


def power(x):
    return x.square().mean(-1)


def weigh(p, scale):
    """The weight of a token whose vector has the mean square p before it gets a fixed length. scale: see `usual`."""
    return scale[0] / (p + scale[1])


def usual(p):
    """The numbers for `weigh`: the mean weight is 1, and short vectors do not count without a limit."""
    least = .1 * p.median()
    return torch.stack([1 / (1 / (p + least)).mean(), least])


class Glimmer(Net):
    def __init__(self, source, T):
        c, self.free = shape(source)
        super().__init__(c, T)
        self.count, self.window, self.sharp = c['num_hidden_layers'], c['sliding_window'], c['qk_scale_factor']
        self.least, self.cap, self.by = c['post_norm_eps'], c['final_logit_softcapping'], c['output_multiplier']
        self.cut.append(self.H * self.HD)
        assert T <= self.window, 'a layer cannot see that far'

    def unit(self, x):
        return x / self.rms(x)

    def close(self, x):
        return x * (x.square().mean(-1, keepdim=True) + self.least).rsqrt()

    def places(self, value):
        """The columns of A and the outputs of the heads, for some order of the values of every head of keys and values [G, HD]."""
        n, own = (self.H + self.G) * self.HD, torch.arange(self.G, device=dev)[:, None] * self.HD
        heads = torch.arange(self.H, device=dev)[:, None] * self.HD + value.repeat_interleave(self.H // self.G, 0)
        return torch.cat([torch.arange(n, device=dev), n + (own + value).flatten(), n + self.G * self.HD + heads.flatten()]), heads.flatten()

    def split(self, Y, L):
        part = lambda x, n: x.view(-1, self.T, n, self.HD).transpose(1, 2)
        q, k, v, g = Y.split(self.cut, -1)
        q, k, v = part(q, self.H), part(k, self.G), part(v, self.G)
        q, k = q / self.rms(q) * self.sharp, k / self.rms(k)
        return (self.turn(q), self.turn(k), v, g) if L.turns else (q, k, v, g)

    def attend(self, q, k, v, g):
        return super().attend(q, k, v) * g.sigmoid()

    def heads(self, L, x):
        """What the heads of the original give for the states x."""
        return self.attend(*self.split(times(self.unit(x) * L.n1, L.A), L))

    def units(self, L, x):
        """What its hidden units give, before that gets its length."""
        return torch.cat([times(gated(times(z, L.M)), L.D) for z in (self.unit(x) * L.n2).split(PART)])

    def scores(self, h, head):
        """The scores of all tokens [rows, tokens] for h, the last states times the last vector, and how fast they change with those before the cap."""
        s = self.cap * (scaled(h, head.T) * (self.by / self.cap)).tanh()
        return s, 1 - (s / self.cap).square()


# ------------------------------------------------------------------------------------------------------------------------------ statistics
def words(source, net):
    """The factor that brings the vector of every token to its length."""
    W = source(WORDS)
    return W, torch.cat([1 / net.rms(W[t].to(dev).float())[:, 0] for t in chunks(len(W), 8192)])


def orders(net, L, s):
    """Orders of values and hidden units that bring small numbers together, what the layer says about the order of the residual stream, and how many
    bits its matrices need, up to a constant. See `orders` in compress.py."""
    G, H, HD = net.G, net.H, net.HD
    a = L.A.float() * fisher(s['ga']).sqrt() * spread(s['z1'], s['u1'])
    o = L.O.float() * fisher(s['go']).sqrt() * spread(s['z3'], s['u3'])
    small, use = level(a[:, (H + G) * HD:(H + 2 * G) * HD], 0).view(G, HD), level(o, 1).view(G, H // G, HD).mean(1)
    value = torch.stack([nest(small[g], use[g], 32) for g in range(G)])
    ins, outs, need = a.shape[1] * level(a, 1), o.shape[0] * level(o, 0), dict(a=level(a, 0).mean().item(), o=level(o, 0).mean().item())
    del a, o
    m = L.M.float() * fisher(s['gm']).sqrt() * spread(s['z2'], s['u2'])
    small, need['m'] = level(m, 0), level(m, 0).mean().item()
    ins += m.shape[1] * level(m, 1)
    del m
    d = L.D.float() * fisher(s['gd']).sqrt() * spread(s['z4'], s['u4'])
    need['d'] = level(d, 0).mean().item()
    hidden = nest(small.unflatten(0, (-1, 2, 16)).sum(1).flatten(), level(d, 1), 16)
    return value, hidden, ins, outs + d.shape[0] * level(d, 0), need


def forward(source, net, ids, folder):
    """Runs the original. The states before every layer go to files. Returns the last ones, and the statistics that need nothing else."""
    S, start, rows = {}, time.time(), chunks(ids.numel(), 4 * net.T)
    W, by = words(source, net)
    state = torch.cat([(W[x.cpu()].to(dev).float() * by[x, None]).bfloat16() for x in ids.flatten().split(8192)])
    del W
    for i, L in load(source, net, range(net.count)):
        np.save(f'{folder}/{i}.npy', state.view(torch.int16).cpu().numpy())
        sizes, shapes = [], Shapes()
        for t in rows:
            x = state[t].float()
            q, k, v, g = net.split(times(net.unit(x) * L.n1, L.A), L)
            shapes.add(k, v)
            r = times(net.attend(q, k, v, g), L.O)
            x = x + net.close(r) * L.c1
            s = net.units(L, x)
            state[t] = (x + net.close(s) * L.c2).bfloat16()
            sizes.append(torch.stack([power(r), power(s)]))
        S['weight', i], S['shape', i] = torch.stack([usual(x) for x in torch.cat(sizes, 1)]), shapes.get()
        if i % 4 == 3:
            log(f'forward {i + 1}, {time.time() - start:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
    return state, S


def ends(source, net, ids, counts, state, S, all):
    """The gradients of the last states: tokens are drawn from the answers of the original. And what the token tables need to know. counts: see `weights` in
    compress.py. all: more texts, which only tell how often every token goes in."""
    head, last = source(HEAD).to(dev).to(HALF), source(TOP + 'norm.weight').to(dev).float()
    gen, N, g, nll = torch.Generator(dev).manual_seed(0), len(state), torch.empty(state.shape, device=dev), []
    wide, often, second = (torch.zeros(n, device=dev) for n in (len(head), len(head), (net.D, net.D)))
    after, counts = torch.cat([ids[:, 1:], ids[:, :1]], 1).flatten(), counts.flatten()
    for t in chunks(N, 1024):
        x, w = state[t].float().requires_grad_(), counts[t]
        with torch.enable_grad():
            h = net.unit(x) * last
        s, slope = net.scores(h.detach(), head)
        p = s.softmax(-1)
        nll.append(-p.gather(1, after[t, None]).clamp(min=1e-30).log())
        second += (h.detach() * w[:, None]).T @ h.detach()
        often += w @ p
        wide += w @ (p * (1 - p) * slope.square())
        drawn = torch.multinomial(p, 1, generator=gen)
        p.scatter_add_(1, drawn, -torch.ones_like(drawn, dtype=torch.float))
        h.backward(scaled(p.mul_(slope).mul_(w[:, None].sqrt()), head) * net.by)
        g[t] = x.grad
    nll, w = torch.cat(nll).view(len(ids), -1), (counts > 0).view(len(ids), -1)
    mean = lambda w: ' '.join(f'{x:.2f}' for x in ((nll * w).sum(1) / w.sum(1)).tolist())
    log(f'mean loss of what the model writes {nll[w].mean():.4f}, in every text:', mean(w), '| of what others write:', mean(~w))
    often = (often / N + torch.bincount(all.flatten(), minlength=len(head)).to(dev) / all.numel()) / 2
    S.update(p=wide / N * net.by**2, often=often, head=second / N, last=last)
    return g


def backward(source, net, g, S, folder):
    """Fisher information of the outputs of all matrices and of the cache, moments of the inputs, orders of the dimensions."""
    N, D, HD, ins, outs, start = len(g), net.D, net.HD, 0, 0, time.time()
    for i, L in load(source, net, range(net.count - 1, -1, -1)):
        state = torch.from_numpy(np.load(f'{folder}/{i}.npy')).to(dev).view(torch.bfloat16)
        s, (w1, w2), form = {}, S['weight', i], S['shape', i]
        s['harm'] = [torch.zeros(net.G, HD, device=dev) for _ in 'kv']

        def add(k, v):
            s[k] = s[k] + v / N if k in s else v / N
        for t in chunks(N, 2 * net.T):
            x = state[t].float().requires_grad_()
            with torch.enable_grad():
                a1 = net.unit(x) * L.n1
                ya = times(a1, L.A)
                q, k, v, gate = net.split(ya, L)
                a3 = net.attend(q, k, v, gate)
                r = times(a3, L.O)
                y = x + net.close(r) * L.c1
                a2 = net.unit(y) * L.n2
                ym = times(a2, L.M)
                a4 = gated(ym)
                u = times(a4, L.D)
                out = y + net.close(u) * L.c2
            got = torch.autograd.grad(out, [x, ya, r, k, v, ym, u], g[t])
            g[t] = got[0]
            one, two = weigh(power(r.detach()), w1), weigh(power(u.detach()), w2)
            for name, z, w in ('ga', got[1], one), ('go', got[2], one), ('gm', got[5], two), ('gd', got[6], two):
                add(name, (1 / w) @ z.square())
            for j, z, w in (1, a1, one), (3, a3, one), (2, a2, two), (4, a4, two):
                add(f'z{j}', w @ z.detach().square())
                add(f'u{j}', w @ z.detach())
            for j, z in enumerate((k, v)):
                most = (z.detach() / form[j][:, None]).abs().amax(-1, keepdim=True)
                s['harm'][j] += (got[3 + j] * most).square().sum((0, 2)) / N
            del got, out, u, a4, ym, a2, y, r, a3, q, k, v, gate, ya, a1, x
        s['value'], s['hidden'], x, y, need = orders(net, L, s)
        ins, outs = ins + x, outs + y
        S.update({(k, i): v for k, v in s.items()})
        S['need', i] = {k: (v, getattr(L, k.upper()).numel()) for k, v in need.items()}
        if i % 4 == 0:
            log(f'backward {i}, {time.time() - start:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
    S['resid'] = nest(outs, ins, 32)
    S['emb'] = g.T @ g / N
    for k in S['need', 0]:
        log(f'bits that {k} needs, from the first layer on, up to a constant:', ' '.join(f"{S['need', i][k][0]:.1f}" for i in range(net.count)))


class Ordered(Statistics):
    """The statistics in the order of the compressed file."""

    def layer(self, i):
        put = lambda v: [x.to(dev) for x in v] if isinstance(v, list) else v.to(dev)
        s = {k[0]: put(v) for k, v in self.S.items() if isinstance(k, tuple) and k[1] == i and k[0] != 'need'}
        value, hidden = s['value'], s['hidden']
        columns, heads = self.net.places(value)
        back = pairs(torch.arange(len(hidden), device=dev)).argsort()
        for names, order in ((('ga',), columns), (('go', 'gd', 'z1', 'u1', 'z2', 'u2'), self.resid), (('z3', 'u3'), heads),
                             (('gm',), back[pairs(hidden)]), (('z4', 'u4'), hidden)):
            for k in names:
                s[k] = s[k][order]
        for k in 'shape', 'harm':
            s[k][1] = s[k][1].gather(1, value)
        return s


def statistics(source, rows, own, o):
    """With the last rows. All of them tell how often a token comes."""
    net, ids = Glimmer(source, rows.shape[1]), torch.as_tensor(rows[-o.few:], device=dev).long()
    os.makedirs(o.work, exist_ok=True)
    put = lambda v: v.cpu() if torch.is_tensor(v) else [x.cpu() for x in v] if isinstance(v, list) and torch.is_tensor(v[0]) else v
    if not os.path.exists(o.work + '/all.pt'):
        state, S = forward(source, net, ids, o.work)
        g = ends(source, net, ids, weights(own[-o.few:]), state, S, torch.as_tensor(rows))
        del state
        backward(source, net, g, S, o.work)
        del g
        torch.save({k: put(v) for k, v in S.items()}, o.work + '/all.pt')
    S = torch.load(o.work + '/all.pt', weights_only=False)
    S['p'], S['emb'], S['head'], S['last'] = (S[k].to(dev) for k in ('p', 'emb', 'head', 'last'))
    probe(source, net, S, o)
    torch.save({k: put(v) for k, v in S.items()}, o.statistics)


# --------------------------------------------------------------------------------------------------------------------------------- measure
def coarse(group, bits):
    """Rounds matrices as a try, and nothing makes up for the errors: to whole steps that do the same harm for all weights, if the statistics are right.
    The numbers need so many bits on average. group: of every matrix the weights [k, n], and factors for its inputs [k, 1] and its outputs [n] that say
    how much a change matters. Returns the matrices, the harm that the statistics expect, and the step."""
    low, high, count, out, harm = -50., 30., sum(W.numel() for W, _, _ in group), [], 0.
    for _ in range(18):
        step, need = 2**((low + high) / 2), 0.
        for W, x, y in group:
            some = slice(None, None, max(1, W.shape[1] // 512))
            q = (W[:, some].float() * x * (y[some] / step)).round_()
            if (q.abs() > 127).float().mean() > .02:  # by far too small a step
                need = math.inf
                break
            p = torch.bincount(q.clamp_(-127, 127).flatten().long() + 127).double() / q.numel()
            need -= torch.xlogy(p, p).sum().item() / math.log(2) * W.numel()
        low, high = ((low + high) / 2, high) if need > bits * count else (low, (low + high) / 2)
    for W, x, y in group:
        new = torch.empty_like(W)
        for t in chunks(W.shape[1], max(1, (1 << 26) // len(W))):
            by = x * y[t]
            w = W[:, t].float() * by
            q = (w / step).round_().mul_(step)
            harm += (q - w).square().sum().item() / 2
            new[:, t] = q.div_(by).to(W.dtype)
        out.append(new)
    return out, harm, step


def measure(source, ids, own, o):
    """How far the answers move if only one part of the model is rounded: the table for the input, the heads of a layer, its hidden units, or the last
    table. A few tokens have gradients that are far larger than what can happen to them, for no answer gets worse than wrong. They say too much about
    what is important, above all in the first layers. So the statistics of every part get a factor: the divergence that was found, over the one that they
    had expected."""
    net, S, N = Glimmer(source, ids.shape[1]), torch.load(o.statistics, weights_only=False), ids.size
    ids, start, harm, take = torch.as_tensor(ids, device=dev).long().flatten(), time.time(), {}, lambda k, i: S[k, i].to(dev)
    counts = weights(own).flatten().cpu()
    W, by = words(source, net)
    # States of the original, with another table, and for every layer with other heads and with other hidden units
    parts = ['first'] + [(k, i) for i in range(net.count) for k in 'am']
    Z = torch.empty(1 + len(parts), N, net.D, dtype=torch.bfloat16, device=dev)
    often, size = (S['often'].to(dev) + o.floor).sqrt()[:, None], S['emb'].to(dev).diagonal().clamp(min=0)
    size = (size + .01 * size.mean()).sqrt()
    get = lambda t: W[t.cpu()].to(dev).float() * by[t, None]
    some = torch.arange(0, len(W), max(1, len(W) // 8192), device=dev)
    step, x = coarse([(get(some), often[some], size)], o.bits)[2], get(ids)
    y = (x * often[ids] * size / step).round_().mul_(step) / (often[ids] * size)
    Z[0], Z[1], harm['first'] = x, y, ((y - x) * size).square().sum().item() / 2 / N
    del W, x, y
    heads = lambda L, x: x + net.close(times(net.heads(L, x), L.O)) * L.c1
    units = lambda L, x: x + net.close(net.units(L, x)) * L.c2
    for i, L in load(source, net, range(net.count)):
        ins, outs = lambda j: spread(take(f'z{j}', i), take(f'u{j}', i)), lambda k: fisher(take(k, i)).sqrt()
        a, m = copy.copy(L), copy.copy(L)
        (a.A, a.O), harm['a', i], _ = coarse([(L.A, ins(1), outs('ga')), (L.O, ins(3), outs('go'))], o.bits)
        (m.M, m.D), harm['m', i], _ = coarse([(L.M, ins(2), outs('gm')), (L.D, ins(4), outs('gd'))], o.bits)
        for t in chunks(N, 8 * net.T):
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
    p, C = (S['p'].to(dev) + o.floor * net.by**2).sqrt()[:, None], S['head'].to(dev).diagonal()
    (other,), harm['last'], _ = coarse([(head, p, (C + .01 * C.mean()).sqrt())], o.bits)
    parts, far = parts + ['last'], torch.zeros(len(parts) + 1, N)
    answers = lambda x, table: net.scores(net.unit(x.to(dev).float()) * last, table)[0].log_softmax(-1)
    for t in chunks(N, 256):
        p = answers(Z[0, t], head)
        for v in range(len(parts)):
            q = answers(Z[v + 1, t], head) if v + 1 < len(Z) else answers(Z[0, t], other)
            far[v, t] = (p.exp() * (p - q)).sum(-1).cpu()
    kl = dict(zip(parts, (far @ counts / N).tolist()))
    by = {k: max(kl[k], 1e-7) / harm[k] for k in parts}
    show = lambda k: (f'{kl[k]:.5f} ({by[k]:.2g} times what was expected; the median {far[parts.index(k)][counts > 0].median():.5f}, where others write '
                      f'{far[parts.index(k)][counts == 0].mean():.5f})')
    log('divergence with a rounded first table', show('first'), '| last table', show('last'))
    for i in range(net.count):
        log(f'layer {i}: heads', show(('a', i)), '| hidden units', show(('m', i)))
    more = {k: .5 * math.log2(v) for k, v in by.items()}
    of = dict(a='a', o='a', m='m', d='m')
    for i in range(net.count):
        for k in 'aomd':
            S['g' + k, i] = S['g' + k, i] * by[of[k], i]
        S['harm', i] = [x * by['a', i] for x in S['harm', i]]
        S['need', i] = {k: (v + more[of[k], i], n) for k, (v, n) in S['need', i].items()}
    S['probe'] = [(i, k, at + more[of[k], i], b) for i, k, at, b in S['probe']]
    S['emb'], S['head'], S['measured'] = S['emb'] * by['first'], S['head'] * by['last'], dict(kl=kl, harm=harm, far=far)
    for k in 'aomd':
        log(f'bits that {k} needs now, from the first layer on, up to a constant:', ' '.join(f"{S['need', i][k][0]:.1f}" for i in range(net.count)))
    torch.save(S, o.out)


# -------------------------------------------------------------------------------------------------------------------------------- rounding
class Moments:
    """Weighted second moments of inputs [rows, k] and targets [rows, n] around their means. They are computed in half precision, from the distances
    to the means of the first rows in units of the usual ones. x, u: mean square and mean of the inputs in the statistics."""

    def __init__(self, x, u, n):
        k = len(x)
        self.size, self.cuts, self.first = spread(x, u)[:, 0] + 1e-30, chunks(k, 4992), None
        self.xx, self.xy = torch.zeros(k, k, device=dev), torch.zeros(k, n, device=dev)
        self.x, self.y, self.w = torch.zeros(k, device=dev), torch.zeros(n, device=dev), 0.

    @staticmethod
    def product(a, b):
        """In full precision if a number is too large for the other one."""
        p = a.T @ b
        return p.float() if p.isfinite().all() else a.T.float() @ b.float()

    def add(self, x, y, w):
        n = len(w)
        if self.first is None:
            p = w / w.sum()
            x0, y0 = p @ x, p @ y
            v = p @ (y - y0).square()
            self.first = x0, y0, (v + .01 * v.mean()).sqrt() + 1e-30
        x0, y0, by = self.first
        x, y, root = (x - x0) / self.size, (y - y0) / by, (w / n).sqrt()[:, None]
        self.x += w @ x
        self.y += w @ y
        self.w += w.sum().item()
        x, y = (x * root).to(HALF), (y * root).to(HALF)
        for j, a in enumerate(self.cuts):
            for b in self.cuts[j:]:
                self.xx[a, b] += self.product(x[:, a], x[:, b]) * n
            self.xy[a] += self.product(x[:, a], y) * n

    def get(self):
        """Second moments of the inputs, those with the targets, and both means. The sums are given away."""
        for j, a in enumerate(self.cuts):
            for b in self.cuts[j + 1:]:
                self.xx[b, a] = self.xx[a, b].T
        (x0, y0, by), x, y, xx, xy = self.first, self.x / self.w, self.y / self.w, self.xx, self.xy
        self.xx = self.xy = None
        xx.div_(self.w).addr_(x, x, alpha=-1).mul_(self.size[:, None]).mul_(self.size)
        xy.div_(self.w).addr_(x, y, alpha=-1).mul_(self.size[:, None]).mul_(by)
        return xx, xy, x0 + x * self.size, y0 + y * by


def root(C, damp):
    """Upper U with U'U = inv(C + damp*diag(C)), and the roots of the diagonal. As `factor` in compress.py, with little memory."""
    s = C.diagonal()
    s = torch.maximum(s, 1e-5 * s.mean() + 1e-20).sqrt()
    F, t = C.flip(0, 1), s.flip(0)
    F.div_(t[:, None]).div_(t)
    F.diagonal().add_(damp)
    L, info = torch.linalg.cholesky_ex(F)
    more = damp / 4
    while info.any():
        log(f'a matrix is not positive: {more:.3f} more damping')
        if not more < 10:
            raise ArithmeticError('the moments are not numbers')
        F.diagonal().add_(more)
        more *= 2
        L, info = torch.linalg.cholesky_ex(F)
    del F
    X = torch.eye(len(C), device=dev)
    torch.linalg.solve_triangular(L, X, upper=False, out=X)
    del L
    return X.flip(0, 1).div_(s), s


def fit(xx, xy, W0, damp, pull):
    """Least squares towards the targets, with a pull to W0. Returns W, and U for the rounding. xy is used up."""
    U, s = root(xx, pull)
    xy.addcmul_(s.square()[:, None], W0, value=pull)
    W = U.T @ (U @ xy)
    if damp != pull:
        del U
        U, _ = root(xx, damp)
    return W, U.contiguous()


class Rounded(Matrix):
    """One rounded matrix. The inputs are whole numbers of up to 8 bits: divided by 256 they are exact in half precision, like nearly all weights, and no
    sum is too large for it, since those of the engine stay below 2^31."""

    def center(self, x, y, zero=None):
        super().center(x, y, zero)
        self.half = self.q[0].to(HALF).div_(256)
        self.q = self.q.cpu()
        return self

    def __call__(self, x):
        x, unit = codes((x - self.zero[0]) * self.a[0])
        return (x.to(HALF).div_(256) @ self.half).float() * (unit * 16384 * self.c[0]) + self.b[0]


class Words:
    """A token table W [tokens, D], rounded in parts, see Table in compress.py. Its numbers go to a file. C: in the order of the dimensions of the file, resid.
    by: factors for the rows."""

    def __init__(self, W, resid, C, importance, step, o, path, by=None):
        (V, D), U = W.shape, root(C, o.damp)[0].contiguous()
        d, parts, every = U.diagonal().clone(), chunks(V, 8192), torch.arange(V, device=dev)
        get = lambda t: W[t.cpu()].to(dev)[:, resid].float() * (1 if by is None else by[t, None])
        self.order = (torch.cat([(get(every[t]) / d).square().sum(1) for t in parts]) * importance).argsort()
        # the sum of 8-bit inputs times weights has to stay below 2^31
        long = torch.cat([(get(self.order[t]) / (step * d)).abs().sum(1) for t in parts])
        self.c = torch.maximum((.5 / importance.sqrt())[self.order], long * (4 * 255 / 2**31 / .95))
        most = torch.stack([(get(self.order[t]) / self.c[t, None]).abs().amax(0) for t in parts]).amax(0)
        self.a, self.path, self.bits, kinds = torch.maximum(step * d, most / 3800), path, 0., []
        out = np.lib.format.open_memmap(path, 'w+', '<i2', (D, V))
        for t in parts:
            v = get(self.order[t]).T.contiguous()[None]
            q, kind = rounded(v.clone(), U[None], self.a[None], self.c[None, t], o.lam)
            while not valid(q, kind).all():
                log('some tokens need larger steps')
                self.c[t] *= 2
                q, kind = rounded(v.clone(), U[None], self.a[None], self.c[None, t], o.lam)
            out[:, t] = q[0].cpu().numpy()
            kinds.append(kind[0].cpu().numpy())
            self.bits += size(kind, v.shape[2]).item()
        out.flush()
        self.kind, self.count = np.concatenate(kinds, 1), V * D

    def table(self, kind):
        """As it will be read [tokens, D], in the order of the file."""
        q, out = np.load(self.path, mmap_mode='r'), torch.empty(len(self.order), len(self.a), dtype=kind, device=dev)
        for t in chunks(len(self.order), 8192):
            w = torch.from_numpy(q[:, t].copy()).to(dev).float()
            out[self.order[t]] = (w * (.25 * self.a)[:, None] * self.c[t]).T.to(kind)
        return out

    def parts(self):
        f = lambda x: x.cpu().numpy()
        return self.path, self.kind, f(.25 * self.c), f(self.order)


def press(net, L, s, width, X, Y, samples, step, o, keep=True):
    """Fits and rounds the matrices of a layer. X, Y [rows, D]: the states of the original and of the rounded model before the layer, and then those
    after it. The first `samples` rows are used, the others are tests. Returns what `ready` needs, and the bits and the count of the numbers of every
    matrix."""
    CH, bits, (w1, w2) = chunks(len(X), 8 * net.T), {}, s['weight']
    learn = [t for t in CH if t.start < samples]
    assert samples == len(X) or samples % (8 * net.T) == 0
    state = lambda Z, t: Z[t].to(dev).float()
    back = lambda c: c / (c.square() + .01 * c.square().mean())  # factors close to 0 cannot correct anything

    def product(name, m, half, imp, pull, crossed=False):
        """crossed: the targets are what the same matrix makes of the inputs of the original."""
        (xx, xy, mx, my), W0 = m.get(), half.float()
        if crossed:
            xy, my = xy @ W0, my @ W0
        W, U = fit(xx, xy, W0, o.damp, pull)
        del xx, xy, W0
        p = Rounded(W[None], U[None], step * U.diagonal()[None], (.5 / fisher(imp).sqrt())[None], o.lam)
        bits[name] = p.bits.sum().item(), W.numel()
        return p.center(mx[None], my[None])

    def closing(f, c):
        """The factors for what the rounded layer returns, fitted with a quarter of the samples."""
        xy = xx = 0
        for t in learn[::4]:
            y = state(Y, t)
            u = net.close(f(y))
            xy, xx = xy + (u * (state(X, t) - y)).sum(0), xx + u.square().sum(0)
        return c + (xy - xx * c) / (xx + .02 * xx.mean())

    # queries, keys, values, gates
    m, p = Moments(s['z1'], s['u1'], net.D), torch.empty(len(X), device=dev)
    for t in CH:
        x = state(X, t)
        r = times(net.heads(L, x), L.O)
        p[t] = power(r)
        X[t] = (x + net.close(r) * L.c1).to(X.device, X.dtype)
        if t.start < samples:
            m.add(net.unit(state(Y, t)) * L.n1, net.unit(x) * L.n1, weigh(p[t], w1))
    fa = product('a', m, L.A, s['ga'], o.damp, True)

    def heads(y):
        """Those of the rounded model: its keys and values come from the compressed cache."""
        q, k, v, g = net.split(fa(net.unit(y) * L.n1), L)
        k, v = (cached(x, u, width[:, j]) for j, (x, u) in enumerate(zip((k, v), s['shape'])))
        return net.attend(q, k, v, g)

    # what follows the heads: towards the residual stream of the original
    m = Moments(s['z3'], s['u3'], net.D)
    for t in learn:
        y = state(Y, t)
        m.add(heads(y), (state(X, t) - y) * back(L.c1) * p[t].sqrt()[:, None], weigh(p[t], w1))
    fo = product('o', m, L.O, s['go'], o.pull)
    c1 = closing(lambda y: fo(heads(y)), L.c1)
    for t in CH:
        y = state(Y, t)
        Y[t] = (y + net.close(fo(heads(y))) * c1).to(Y.dtype)
    # hidden units
    m = Moments(s['z2'], s['u2'], net.D)
    for t in CH:
        x = state(X, t)
        u = net.units(L, x)
        p[t] = power(u)
        X[t] = (x + net.close(u) * L.c2).to(X.device, X.dtype)
        if t.start < samples:
            m.add(net.unit(state(Y, t)) * L.n2, net.unit(x) * L.n2, weigh(p[t], w2))
    fm = product('m', m, L.M, s['gm'], o.damp, True)
    # what follows them
    m = Moments(s['z4'], s['u4'], net.D)
    for t in learn:
        y = state(Y, t)
        want = (state(X, t) - y) * back(L.c2) * p[t].sqrt()[:, None]
        for z, u, w in zip((net.unit(y) * L.n2).split(PART), want.split(PART), weigh(p[t], w2).split(PART)):
            m.add(gated(fm(z)), u, w)
    fd = product('d', m, L.D, s['gd'], o.pull)
    units = lambda y: torch.cat([fd(gated(fm(z))) for z in (net.unit(y) * L.n2).split(PART)])
    c2 = closing(units, L.c2)
    for t in CH:
        y = state(Y, t)
        Y[t] = (y + net.close(units(y)) * c2).to(Y.dtype)
    if not keep:
        return None, bits
    f = lambda x: x.cpu().numpy()
    unit_k, unit_v = (x / 127 for x in s['shape'])
    ones = lambda n: torch.ones(n * net.HD, device=dev)
    up = torch.ones(L.M.shape[1], device=dev).view(-1, 2, 16)
    up[:, 1] = fd.a[0].view(-1, 16)  # the scales of the hidden units go into one of their two factors
    inputs = lambda p, n: (f(n * p.a[0]), f(p.zero[0] * p.a[0]))
    (n1, z1), (n2, z2) = inputs(fa, L.n1), inputs(fm, L.n2)
    return dict(m=[fa.parts(unit=torch.cat([ones(net.H + net.G), 1 / unit_v.flatten(), ones(net.H)])), fo.parts(), fm.parts(unit=up.flatten()), fd.parts()],
                n1=n1, z1=z1, n2=n2, z2=z2, ao=f(fo.a[0] * unit_v.repeat_interleave(net.H // net.G, 0).flatten()), zo=f(fo.zero[0] * fo.a[0]),
                zd=f(fd.zero[0] * fd.a[0]), nq=f(net.sharp * unit_k), nk=f(1 / unit_k), c1=f(c1), c2=f(c2), cache=f(width.view(net.G, -1, 16))), bits


# ------------------------------------------------------------------------------------------------------------------------------------ size
def room(S, o):
    """Bits for all numbers. The vocabulary, vectors and directories need the rest of the file, about."""
    return 8 * (o.size * 1e9 - 75 * len(S['p']))


def probe(source, net, S, o):
    """How many bits the matrices of some layers get with two steps. The texts are those of the statistics."""
    stats, S['probe'], step = Ordered(S, net), [], o.step
    width, _ = widths(stats, net.count, o.cache)
    aim = room(S, o) / (sum(n for i in range(net.count) for _, n in S['need', i].values()) + 2 * net.D * len(S['p']))
    for i, L in load(source, net, sorted({net.count * k // 8 for k in (1, 3, 5, 7)})):
        s, tick = stats.layer(i), time.time()
        L.reorder(net, stats.resid, s['value'], s['hidden'])
        state = torch.from_numpy(np.load(f'{o.work}/{i}.npy')).to(dev).view(torch.bfloat16)[:, stats.resid]

        def look(step):
            _, bits = press(net, L, s, width[i], state.clone(), state.clone(), len(state), step, o, False)
            log(f'layer {i}, step {step:.2g}:', ' '.join(f'{k} {b / n:.2f}' for k, (b, n) in bits.items()), f'{time.time() - tick:.0f} s')
            return bits
        bits, tries = look(step), 0
        while not S['probe'] and tries < 5:  # the first layer shows which steps give about the bits that there will be: half a bit more, half a bit less
            more = sum(b for b, _ in bits.values()) / sum(n for _, n in bits.values()) - aim - .5
            if abs(more) < .5:
                break
            step, tries = step * 2**more, tries + 1
            bits = look(step)
        for x, got in (step, bits), (2 * step, look(2 * step)):
            S['probe'] += [(i, k, math.log2(x), b / n) for k, (b, n) in got.items()]


class Rate:
    """Chooses the step of every layer so that all of them together get a number of bits. These grow evenly with the logarithm of a weight in steps."""

    def __init__(self, S, count, bits):
        self.need, self.left, self.slope, self.base, self.last = [S['need', i] for i in range(count)], bits, {}, {}, None
        for k in self.need[0]:
            seen = {}
            for i, name, at, b in S['probe']:
                if name == k:
                    seen.setdefault(i, []).append((at, b))
            self.slope[k] = np.mean([(p[0][1] - p[1][1]) / (p[1][0] - p[0][0]) for p in seen.values()])
            self.base[k] = np.mean([b - self.slope[k] * (self.need[i][k][0] - at) for i, p in seen.items() for at, b in p])

    def step(self, i):
        """For layer i, if all later ones get the same. It changes slowly, so that the last layers do not have to make up for the others."""
        x = [(n * (self.base[k] + self.slope[k] * need), n * self.slope[k]) for l in self.need[i:] for k, (need, n) in l.items()]
        step = 2**((sum(a for a, _ in x) - self.left) / sum(b for _, b in x))
        self.last = min(max(step, .97 * self.last), 1.03 * self.last) if self.last else step
        return self.last

    def done(self, i, step, bits):
        for k, (b, n) in bits.items():
            self.left -= b
            self.base[k] += .2 * (b / n - self.base[k] - self.slope[k] * (self.need[i][k][0] - math.log2(step)))


# ------------------------------------------------------------------------------------------------------------------------------------- run
class Parts:
    """Packs the finished layers in the background, and keeps them on the disk until all of them can be put into one file."""

    def __init__(self, folder):
        self.folder, self.pool, self.last = folder, ThreadPoolExecutor(1), None
        os.makedirs(folder, exist_ok=True)

    def save(self, name, x):
        with open(f'{self.folder}/{name}.tmp', 'wb') as f:
            pickle.dump(x, f, 4)
        os.replace(f'{self.folder}/{name}.tmp', f'{self.folder}/{name}.pickle')

    def layer(self, i, record):
        self.finish()
        self.last = self.pool.submit(self.write, i, record)

    def write(self, i, record):
        l = ready(record)
        for j, x in enumerate(l['ready']):
            np.save(f'{self.folder}/{i}-{j}.npy', x[0])
        self.save(i, l | dict(ready=[x[1:] for x in l['ready']]))

    def finish(self):
        if self.last:
            self.last.result()

    def keep(self, i, X, Y, rest):
        """Everything that the run needs to go on with layer i another time."""
        self.finish()
        for name, x in ('X', X), ('Y', Y):
            to = np.lib.format.open_memmap(f'{self.folder}/state-{i}-{name}.npy', 'w+', '<i2', tuple(x.shape))
            for t in chunks(len(x), 8192):
                to[t] = x[t].view(torch.int16).cpu().numpy()
            to.flush()
            del to
        torch.save((i, rest), f'{self.folder}/state.tmp')
        os.replace(f'{self.folder}/state.tmp', f'{self.folder}/state.pt')
        for x in Path(self.folder).glob('state-*.npy'):
            if int(x.name.split('-')[1]) != i:
                x.unlink()

    def again(self):
        """What `keep` has kept, or nothing."""
        if not os.path.exists(f'{self.folder}/state.pt'):
            return None
        i, rest = torch.load(f'{self.folder}/state.pt', weights_only=False)
        get = lambda name: torch.from_numpy(np.load(f'{self.folder}/state-{i}-{name}.npy')).view(torch.bfloat16)
        return i, get('X'), get('Y').to(dev), rest


def compare(net, X, Y, first, second, ids, kinds, own):
    """The answers for the last states X and Y, with a table and a vector each. Those count that come before a token that the model itself writes. Of rows
    whose kind begins with `public` only the tokens 256 to 510 count, as in the comparisons of GGUF files with llama.cpp."""
    sums = {}
    for r, kind in enumerate(kinds):
        t = slice(r * net.T, (r + 1) * net.T)
        p, q = (net.scores(net.unit(Z[t].to(dev).float()) * last, head)[0].log_softmax(-1) for Z, (head, last) in ((X, first), (Y, second)))
        at = torch.arange(256, 511, device=dev) if kind.startswith('public') else torch.as_tensor(np.flatnonzero(own[r][1:]), device=dev)
        if not len(at):
            continue
        after, p, q = ids[r, at + 1, None], p[at], q[at]
        v = (p.exp() * (p - q)).sum(-1), -p.gather(1, after)[:, 0], -q.gather(1, after)[:, 0], (p.argmax(-1) == q.argmax(-1)).float()
        sums.setdefault(kind, []).append([x.mean().item() for x in v])
    for name, some in ('all others', [k for k in sums if not k.startswith('public')]), ('all public', [k for k in sums if k.startswith('public')]):
        if some:
            sums[name] = [np.mean(sums[k], 0) for k in some]  # every kind counts the same
    for name, v in sums.items():
        kl, a, b, same = np.mean(v, 0)
        log(f'  {name:12s} KL {kl:.4f}  loss {a:.4f} -> {b:.4f}  same first choice {same:.3f}')


def run(source, train, test, kinds, own, o):
    net, S = Glimmer(source, train.shape[1]), torch.load(o.statistics, weights_only=False)
    stats, start, out, resid = Ordered(S, net), time.time(), Parts(o.parts), S['resid'].to(dev)
    ids, samples = torch.as_tensor(np.concatenate([train, test]), device=dev).long(), train.size
    left, begin = room(S, o), 0
    if again := out.again():
        begin, X, Y, (first, second, by, rate, total) = again
        log(f'goes on with layer {begin}')
    else:
        step = Rate(S, net.count, .9 * left).step(0)
        # The table for the input stays on the disk when the engine runs, the other one is needed for every token.
        W, by = words(source, net)
        X = torch.empty(ids.numel(), net.D, dtype=torch.bfloat16)
        for t in chunks(len(X), 8192):
            x = ids.flatten()[t]
            X[t] = (W[x.cpu()].to(dev).float() * by[x, None])[:, resid].bfloat16().cpu()
        first = Words(W, resid, stats.whole('emb'), S['often'].to(dev) + o.floor, step * o.words, o, f'{o.parts}/first.npy', by)
        Y = first.table(torch.bfloat16)[ids.flatten()]
        W = source(HEAD)
        second = Words(W, resid, stats.whole('head'), S['p'].to(dev) + o.floor * net.by**2, step * o.words, o, f'{o.parts}/last.npy')
        del W
        log(f'token tables: {first.bits / first.count:.2f} and {second.bits / second.count:.2f} bits, {(first.bits + second.bits) / 8e9:.3f} GB')
        rate, total = Rate(S, net.count, left - first.bits - second.bits), {}
    width, loss = widths(stats, net.count, o.cache)
    log(f'cache: {width.float().mean().item():.2f} bits, expected divergence {loss:.4f}')
    some = [*range(0, len(train), max(1, len(train) // 32)), *range(len(train), len(ids))]  # the texts for flash.py
    for i, L in load(source, net, range(begin, min(net.count, o.stop or net.count))):
        tick, s, step = time.time(), stats.layer(i), rate.step(i)
        torch.cuda.reset_peak_memory_stats() if dev == 'cuda' else None
        L.reorder(net, resid, s['value'], s['hidden'])
        record, bits = press(net, L, s, width[i], X, Y, samples, step, o)
        rate.done(i, step, bits)
        out.layer(i, record)
        del record
        if i in o.after:
            np.save(f'{o.parts}/after-{i}.npy', torch.cat([Y[r * net.T:(r + 1) * net.T].cpu() for r in some]).view(torch.int16).numpy())
        for k, (b, n) in bits.items():
            a = total.setdefault(k, [0., 0])
            a[0], a[1] = a[0] + b, a[1] + n
        far = torch.cat([power(Y[t].float() - (x := X[t].to(dev).float())) / power(x) for t in chunks(len(X), 8 * net.T)])
        log(f'layer {i}, step {step:.3g}:', ' '.join(f'{k} {b / n:.2f}' for k, (b, n) in bits.items()), f'| error {far[:samples].mean():.4f}, new texts '
            f'{far[samples:].mean():.4f} | {time.time() - tick:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
        if (i + 1) % o.every == 0 or i + 1 in (o.stop, net.count):
            out.keep(i + 1, X, Y, (first, second, by, rate, total))
    if o.stop and o.stop < net.count:
        return log(f'stopped before layer {o.stop}')
    # the last vector, fitted again
    last, xy, xx = S['last'].to(dev)[resid], 0, 0
    for t in chunks(samples, 8 * net.T):
        x, y = net.unit(X[t].to(dev).float()), net.unit(Y[t].float())
        xy, xx = xy + (x * y).sum(0), xx + y.square().sum(0)
    again = last * (1 + (xy - xx) / (xx + .02 * xx.mean()))
    out.finish()
    f, c = lambda x: x.cpu().numpy(), source.config['text_config']
    if o.after:
        np.savez(f'{o.parts}/after.npz', ids=f(ids[some]), kinds=[''] * (len(some) - len(kinds)) + list(kinds), spot=f(resid), size=f(second.a), first=1 / by.median().item(), raw=1 / net.by)
    kind, scale, order = second.parts()[1:]
    out.save('whole', dict(kv=net.G, heads=net.H, head=net.HD, hidden=c['intermediate_size'], eps=net.eps, speed=net.speed, top=0, window=net.window,
                           ways=GATED | CLOSED, muse=dict(least=net.least, cap=net.cap, free=net.free), norm=f(again * second.a), input=f(first.a),
                           first=first.parts()[1:], table=(kind, scale * net.by, order), note=dict(size=o.size, cache=o.cache, rows=len(train))))
    bits, count = (sum(v[j] for v in total.values()) for j in (0, 1))
    log(' '.join(f'{k} {b / n:.3f}' for k, (b, n) in total.items()), f'| {bits / count:.3f} bits for each of {count / 1e9:.2f} billion weights, '
        f'{(bits + first.bits + second.bits) / 8e9:.3f} GB, {time.time() - start:.0f} s')
    if o.keep:
        torch.save(dict(want=X, got=Y.cpu(), resid=resid.cpu(), ids=ids.cpu(), kinds=kinds, samples=samples), o.keep)
    X, Y = X[samples:].to(dev), Y[samples:].clone()
    head = source(HEAD).to(dev)[:, resid].to(HALF)
    compare(net, X, Y, (head, last), (second.table(HALF), again), ids[len(train):], kinds, own)


def join(source, o):
    """Writes the file."""
    start, get = time.time(), lambda x: pickle.load(open(f'{o.parts}/{x}.pickle', 'rb'))
    m, layers = get('whole'), []
    for i in range(source.config['text_config']['num_hidden_layers']):
        l = get(i)
        layers.append(l | dict(ready=[(np.load(f'{o.parts}/{i}-{j}.npy', mmap_mode='r'), *x) for j, x in enumerate(l['ready'])]))
    for k, name in ('table', 'last'), ('first', 'first'):
        m[k] = np.load(f'{o.parts}/{name}.npy', mmap_mode='r'), *m[k]
    note = dict(kind='large', name='Muse Glimmer 1.5 30B', license='Apache-2.0', origin='https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B',
                changes='weights rounded and fitted anew', options=m.pop('note'))
    text = None
    if o.text:
        from zerodram.text import from_openai
        path = Path(o.parts) / 'tokenizer.json'
        path.write_bytes(source.read('tokenizer.json'))
        text = from_openai(path)
    n = write_large(o.out, m | dict(layers=layers), (), o.positions, text, note, os.cpu_count())
    log(f'{o.out}: {n / 1e9:.3f} GB, {time.time() - start:.0f} s')


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0], formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('task', choices=['statistics', 'measure', 'run', 'join'])
    p.add_argument('model', help='the original: a folder, or its place on huggingface.co')
    p.add_argument('--data', help='texts of glimmer_texts.py')
    p.add_argument('--statistics', help='file of the statistics')
    p.add_argument('--work', default='states', help='statistics: folder for states, 13 kB for every token and layer')
    p.add_argument('--parts', help='folder for finished layers')
    p.add_argument('--rows', type=int, default=256, help='run: sample texts, a multiple of 8')
    p.add_argument('--few', type=int, default=40, help='statistics: sample texts, the last ones')
    p.add_argument('--length', type=int, default=1024, help='tokens of a text')
    p.add_argument('--size', type=float, default=8.7, help='GB of the file')
    p.add_argument('--step', type=float, default=1e-5, help='statistics: harm that a rounding may do, for the first trial')
    p.add_argument('--words', type=float, default=1, help='times the step for the token tables')
    p.add_argument('--floor', type=float, default=4e-6, help='least importance of a token')
    p.add_argument('--cache', type=float, default=6.5, help='bits per number of the conversations')
    p.add_argument('--lam', type=float, default=.5, help='price of a bit in steps^2')
    p.add_argument('--damp', type=float, default=.1, help='pull to the original weights, and noise on the inputs')
    p.add_argument('--pull', type=float, default=.3, help='the same for what goes into the residual stream')
    p.add_argument('--keep', help='run: file for the last states')
    p.add_argument('--every', type=int, default=8, help='run: after so many layers all that is needed to go on another time is kept in PARTS, 27 kB for every token')
    p.add_argument('--stop', type=int, default=0, help='run: stop before this layer. The same command without it goes on from there')
    p.add_argument('--after', type=int, nargs='*', default=[], help='run: keep the states of some texts after these layers, for flash.py')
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
    own, own_test = (data[k][:, :o.length] if k in data else np.ones(x.shape, bool) for k, x in (('own', rows), ('own_test', test)))
    if o.task == 'statistics':
        return statistics(source, rows, own, o)
    if o.task == 'measure':
        some = slice(None, 12 * max(1, len(rows) // 12), max(1, len(rows) // 12))
        return measure(source, rows[some, :512], own[some, :512], o)
    assert o.rows + o.few <= len(rows) and o.rows % 8 == 0
    run(source, rows[:o.rows], test, [str(x) for x in data['names']], own_test, o)


if __name__ == '__main__':
    main()
