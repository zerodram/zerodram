"""Makes the file with which the engine guesses several words at once for gpt-oss-20b.

    flare.py MODEL.zdram NET SEEN.npz OUT.scout TEXTS...

NET is the folder of a DFlare network for this model, with model.safetensors and config.json. The one that was used is
AngelSlim/Gpt-oss-20b-dflare on Hugging Face, by Tencent, with the Apache License 2.0. SEEN.npz: what gptoss.py saw when it made the file
of the model. TEXTS: files with text, or with numbers of tokens (.i32, 32 bits each). They should be like those that the model will write:
its own answers.

The network has 767 million weights in 16 bits. The engine reads nearly all of them for every guess, so they get 4 bits here. Every product
is rounded with what goes into it: the errors of a weight are made up for by those that come after it (GPTQ), one layer after the other,
and each sees what the rounded layers before it make. The states of the model that the network starts from come from the engine, which
needs such a file for that. So the first one is only rounded. src/flare.hpp has the layout, and docs/scout.md says what the guesses are worth.

Needs numpy, the library of the engine, 6 GB of memory, and five minutes."""
import argparse
import ctypes
import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path

import numpy as np

import zerodram as zd

HEAD, CHECKS, PIECE, PLACES, STATES = 4096, 512, 1 << 20, 8, 16
FIRST, LAST = 16, 256  # words of a conversation that it knows: so many of the first ones and of the last ones
HD, EPS = 64, 1e-5
# The log odds that a guess is right: the first number, and the second one times those of its share among the 16 best ones. For the words
# one, two and three places ahead, measured with 667 places in twelve answers of gpt-oss-20b.
SURE = (.03, .84), (-.12, .88), (-.26, .89)
np.seterr(all='ignore')  # Accelerate reports errors in products that have none
started = time.time()


def log(*a):
    print(f'{time.time() - started:4.0f} s ', *a, flush=True)


def tensors(path):
    """The weights of a safetensors file in single precision."""
    raw = np.memmap(path, 'u1', 'r')
    n = struct.unpack('<Q', raw[:8].tobytes())[0]
    out = {}
    for name, v in json.loads(raw[8:8 + n].tobytes()).items():
        if name != '__metadata__':
            x = raw[8 + n + v['data_offsets'][0]:8 + n + v['data_offsets'][1]].tobytes()
            if v['dtype'] == 'BF16':
                x = (np.frombuffer(x, '<u2').astype('<u4') << 16).view('<f4')
            else:
                x = np.frombuffer(x, {'F32': '<f4', 'F16': '<f2'}[v['dtype']]).astype('f')
            out[name] = x.reshape(v['shape'])
    return out


def speeds(theta, o):
    """How fast the pairs of a head turn for long texts (YaRN), and what the sines and cosines are multiplied with."""
    f = 1 / theta**(np.arange(0, HD, 2) / HD)
    low, high = (HD * math.log(o['original_max_position_embeddings'] / (o[k] * 2 * math.pi)) / (2 * math.log(theta)) for k in ('beta_fast', 'beta_slow'))
    if o.get('truncate', True):
        low, high = math.floor(low), math.ceil(high)
    ramp = np.clip((np.arange(HD // 2) - max(low, 0)) / (min(high, HD - 1) - max(low, 0)), 0, 1)
    return f / o['factor'] * ramp + f * (1 - ramp), .1 * math.log(o['factor']) + 1


def rms(x, w):
    return x / np.sqrt((x * x).mean(-1, keepdims=True) + EPS) * w


class Net:
    """The network. Its products are exact until `rounded` has another version of them: codes [outputs, inputs], the step of every output,
    a factor for every input, and the bias."""

    def __init__(self, folder):
        c = json.loads((Path(folder) / 'config.json').read_text())
        self.t = t = tensors(Path(folder) / 'model.safetensors')
        o = c['dflash_config']
        self.after, self.mask = o['target_layer_ids'], o['mask_token_id']
        self.dim, self.heads, self.kv, self.hidden = (c[k] for k in ('hidden_size', 'num_attention_heads', 'num_key_value_heads', 'intermediate_size'))
        self.layers = c['num_hidden_layers']
        assert c.get('head_dim', HD) == HD and abs(c['rms_norm_eps'] - EPS) < 1e-9 and c['hidden_act'] == 'silu'
        self.speed, self.swell = speeds(c['rope_theta'], c['rope_scaling'])
        w = t['layer_fusion_weights'].astype('d')
        w = np.exp(w - w.max(1, keepdims=True))
        self.mix = (w / w.sum(1, keepdims=True)).astype('f')
        self.rounded = {}

    def names(self, l):
        """The products of a layer, in the order of the file. Those with the same inputs are one."""
        a, m = f'layers.{l}.self_attn.', f'layers.{l}.mlp.'
        return ([a + 'k_proj_target', a + 'v_proj_target'], [a + 'q_proj', a + 'k_proj', a + 'v_proj'], [a + 'o_proj'],
                [m + 'gate_proj', m + 'up_proj'], [m + 'down_proj'])

    def weights(self, names):
        w = np.concatenate([self.t[n + '.weight'] for n in names])
        return w, np.concatenate([self.t.get(n + '.bias', np.zeros(len(self.t[n + '.weight']), 'f')) for n in names])

    def multiply(self, names, x):
        if names[0] not in self.rounded:
            w, b = self.weights(names)
            return x @ w.T + b
        codes, step, fit, b = self.rounded[names[0]]
        x = x * fit
        s = np.abs(x).max(1, keepdims=True) / 127 + 1e-30  # as the engine does it
        return np.rint(x / s) * s @ (codes.astype('f') * step[:, None]).T + b

    def turn(self, x, position):  # [heads, rows, HD]
        a = np.asarray(position)[:, None] * self.speed
        c, s = np.cos(a) * self.swell, np.sin(a) * self.swell
        x, y = x[..., :HD // 2], x[..., HD // 2:]
        return np.concatenate([x * c - y * s, y * c + x * s], -1).astype('f')

    def keys(self, l, x, name, position):  # [rows, heads * HD]
        x = rms(x.reshape(len(x), -1, HD), self.t[f'layers.{l}.self_attn.{name}_norm.weight'])
        return self.turn(x.transpose(1, 0, 2), position)

    def past(self, l, states, position, before=lambda names, x: None):
        """What a layer knows of some words, from the states of the model [rows, states, dim]."""
        names = self.names(l)[0]
        x = rms(np.einsum('nth,t->nh', states.astype('f'), self.mix[l]), self.t['hidden_norm.weight'])
        before(names, x)
        y, own = self.multiply(names, x), self.kv * HD
        return self.keys(l, y[:, :own], 'k', position), y[:, own:].reshape(len(y), -1, HD).transpose(1, 0, 2)

    def run(self, texts, places, h, before=lambda names, x: None):
        """The states for groups of words. texts: the states of the model for each. places: the number of a text, and that of the last word
        that is known. h [places * n, dim]: the vectors of these words and of the empty places after them. before(names, inputs) is called
        before every product."""
        n, h = len(h) // len(places), h.copy()
        position = np.concatenate([np.arange(at, at + n) for _, at in places])
        A, own, M, ends = self.heads * HD, self.kv * HD, self.hidden, np.cumsum([0] + [len(x) for x in texts])
        for l in range(self.layers):
            _, heads, join, gates, down = self.names(l)
            k, v = self.past(l, np.concatenate(texts), np.concatenate([np.arange(len(x)) for x in texts]), before)
            x = rms(h, self.t[f'layers.{l}.input_layernorm.weight'])
            before(heads, x)
            y = self.multiply(heads, x)
            q, own_k = self.keys(l, y[:, :A], 'q', position), self.keys(l, y[:, A:A + own], 'k', position)
            own_v, o = y[:, A + own:].reshape(len(y), -1, HD).transpose(1, 0, 2), np.empty((len(y), A), 'f')
            for i, (text, at) in enumerate(places):
                see = ends[text] + np.r_[0:min(at, FIRST), max(min(at, FIRST), at - LAST):at]
                rows = slice(i * n, i * n + n)
                w = q[:, rows].reshape(self.kv, -1, HD) @ np.concatenate([k[:, see], own_k[:, rows]], 1).transpose(0, 2, 1) / HD**.5
                w = np.exp(w - w.max(-1, keepdims=True))
                w = w / w.sum(-1, keepdims=True) @ np.concatenate([v[:, see], own_v[:, rows]], 1)
                o[rows] = w.reshape(self.heads, n, HD).transpose(1, 0, 2).reshape(n, A)
            del k, v, y, q, own_k, own_v
            before(join, o)
            h += self.multiply(join, o)
            x = rms(h, self.t[f'layers.{l}.post_attention_layernorm.weight'])
            before(gates, x)

            def units():
                for i in range(0, len(x), 4096):
                    y = self.multiply(gates, x[i:i + 4096])
                    yield y[:, :M] / (1 + np.exp(-y[:, :M])) * y[:, M:]

            before(down, units)
            h += np.concatenate([self.multiply(down, u) for u in units()])
        return rms(h, self.t['norm.weight'])


def moments(x):
    """The second moments of some rows around their mean, which a bias takes care of. x: an array, or a function that gives its parts."""
    all_, sum_, n, middle = 0, 0, 0, None
    for p in x() if callable(x) else (x[i:i + 4096] for i in range(0, len(x), 4096)):
        middle = p.mean(0) if middle is None else middle
        p = p - middle
        all_, sum_, n = all_ + p.T @ p, sum_ + p.sum(0, dtype='d'), n + len(p)
    mean = (sum_ / n).astype('f')
    return all_ / n - np.outer(mean, mean), mean + middle


def factor(m, damp):
    """An upper triangular matrix. Its transpose times it is the inverse of m."""
    m = m[::-1, ::-1].astype('d' if len(m) < 5000 else 'f')
    while True:
        m[np.diag_indices(len(m))] += damp
        try:
            return np.triu(np.linalg.inv(np.linalg.cholesky(m)[::-1, ::-1])).astype('f')
        except np.linalg.LinAlgError:
            damp *= 3


def round_off(w, bias, m=None, mean=0, damp=.01, block=128):
    """Codes from -8 to 7 for the weights w [outputs, inputs]. m, mean: of the inputs, see moments(). Every input has a factor that makes
    the inputs and their weights equally large. What the rounding of an input does wrong goes to those that say the same."""
    D, carry = w.shape[1], m is not None
    size = np.sqrt((w * w).mean(1, keepdims=True)) + 1e-12
    fit = np.sqrt(((w / size)**2).mean(0)) + 1e-12
    fit = np.sqrt(fit / (np.sqrt(np.diag(m)) + 1e-12 if carry else 1))
    fit = np.clip(fit / np.median(fit), 1 / 32, 32).astype('f')
    v = (w / fit).astype('f')
    m = (m * fit * fit[:, None]).astype('f') if carry else np.diag(fit * fit)
    g = np.diag(m).copy()
    least, step = np.full(len(v), np.inf, 'f'), np.zeros(len(v), 'f')
    usual = np.sqrt((v * v * g).sum(1) / g.sum())
    for a in np.geomspace(.18, .55, 12):
        s = (a * usual).astype('f')[:, None]
        e = ((np.clip(np.rint(v / s), -8, 7) * s - v)**2 * g).sum(1)
        step, least = np.where(e < least, s[:, 0], step), np.minimum(e, least)
    if carry:
        order = np.argsort(-g)
        u, t = factor(m[order][:, order], damp * g.mean()), v[:, order].copy()
        q = np.empty_like(t)
        for b in range(0, D, block):
            e = min(D, b + block)
            wrong = np.empty((len(t), e - b), 'f')
            for i in range(b, e):
                q[:, i] = np.clip(np.rint(t[:, i] / step), -8, 7)
                r = wrong[:, i - b] = (t[:, i] - q[:, i] * step) / u[i, i]
                t[:, i + 1:e] -= r[:, None] * u[i, i + 1:e]
            t[:, e:] -= wrong @ u[b:e, e:]
        q = q[:, np.argsort(order)]
    else:
        q = np.clip(np.rint(v / step[:, None]), -8, 7)
    y = q @ m  # the best step for these codes
    best = (y * v).sum(1) / np.maximum((y * q).sum(1), 1e-30)
    step = np.where((best > .5 * step) & (best < 2 * step), best, step).astype('f')
    off = q * step[:, None] - v
    lost = float(((off @ m) * off).sum() / ((v @ m) * v).sum())
    return (q.astype('i1'), step, fit, (bias - off @ (mean * fit)).astype('f') if carry else bias), lost


def pack(codes):
    """Panels of 16 outputs. For 8 inputs of a panel 64 bytes, 16 for every four outputs: the first two in the low bits, 8 bytes each."""
    c = codes.view('u1').reshape(len(codes) // 16, 4, 4, -1, 8) & 15  # [panels][fours][outputs][inputs / 8][8]
    return (c[:, :, :2] | c[:, :, 2:] << 4).transpose(0, 3, 1, 2, 4).ravel()


def product(rounded, own=1, gates=False, order=slice(None)):
    """The parts of a product. own: factors for its inputs. gates: 16 gates, then the 16 numbers that they are for. order: that of the inputs."""
    codes, step, fit, bias = rounded
    if gates:
        turn = np.arange(len(codes)).reshape(2, -1, 16).transpose(1, 0, 2).ravel()
        codes, step, bias = codes[turn], step[turn], bias[turn]
    return [(own * fit)[order].astype('<f4'), step.astype('<f4'), bias.astype('<f4'), pack(np.ascontiguousarray(codes[:, order]))]


def save(path, model, data, shape, after, swell, sure, magic=b'ZDFLARE1', more=b'', piece=PIECE):
    """Writes the parts of a file for this model, with a head before them. shape: dim, heads, kv, hidden, layers and places."""
    at, spots = HEAD, []
    for x in data:
        spots.append(at)
        at += -(-x.nbytes // 64) * 64
    image = np.zeros(at, 'u1')
    for spot, x in zip(spots, data):
        image[spot:spot + x.nbytes] = np.ascontiguousarray(x).view('u1').ravel()
    with open(model, 'rb') as f:
        f.seek(216)
        digest = f.read(32)
    check = zd.core.library().zd_checksum
    check.argtypes, check.restype = (ctypes.c_void_p, ctypes.c_int64), ctypes.c_uint32
    sums = [check(image[i:].ctypes.data, min(piece, at - i)) for i in range(HEAD, at, piece)]
    if len(sums) > (HEAD - CHECKS) // 4:
        raise ValueError('the network is too large')
    numbers = [*after, *[0] * (STATES - len(after))]
    odds = [x for pair in (*sure, *[sure[-1]] * PLACES)[:PLACES] for x in pair]

    def head(own):
        h = struct.pack(f'<8sq7i{STATES}if{2 * PLACES}f', magic, at, *shape, len(after), *numbers, swell, *odds)
        return (h + digest + own + more).ljust(CHECKS, b'\0') + struct.pack(f'<{len(sums)}I', *sums).ljust(HEAD - CHECKS, b'\0')

    image[:HEAD] = np.frombuffer(head(hashlib.sha256(head(bytes(32))).digest()), 'u1')
    image.tofile(path)


def write(path, model, net, last, places=4, hello=None, sure=SURE):
    """The file for this model. last: how large the last states of the model are, by which gptoss.py has multiplied its table. hello: the
    first words of a chat, and what a conversation keeps of them."""
    t = net.t
    words, records = hello if hello else (np.full(FIRST, -1), np.zeros((FIRST, net.layers * net.kv * 2 * HD)))
    data = [net.empty.astype('<f4'), net.mix.astype('<f4'), net.speed.astype('<f8'), (t['norm.weight'] / last).astype('<f4'), np.asarray(words).astype('<i4'), records.astype('<f2')]
    for l in range(net.layers):
        p = f'layers.{l}.'
        data += [t[p + f'self_attn.{n}_norm.weight'].astype('<f4') for n in 'qk']
        size = t['hidden_norm.weight'], t[p + 'input_layernorm.weight'], 1, t[p + 'post_attention_layernorm.weight'], 1
        for i, (names, own) in enumerate(zip(net.names(l), size)):
            data += product(net.rounded[names[0]], own, i == 3)
    save(path, model, data, (net.dim, net.heads, net.kv, net.hidden, net.layers, places), net.after, net.swell, sure)


def numbers(m, files, size=1024, most=24000):
    """Pieces of the texts, from all of the files in turn."""
    pieces = []
    for f in map(Path, files):
        ids = np.fromfile(f, '<i4') if f.suffix == '.i32' else np.array(m.encode(f.read_text('utf8', 'replace')))
        pieces.append([ids[i:i + size] for i in range(0, len(ids), size) if len(ids) - i >= 16])
    out, n = [], 0
    for turn in range(max(map(len, pieces))):
        for p in pieces:
            if turn < len(p) and n < most:
                out.append(p[turn])
                n += len(out[-1])
    return out


def fit(m, net, model, last, texts, first, rows=18000):
    """Rounds the network with these texts. first: a path for a file that is only good for the states of the model. Returns what
    a conversation keeps of the beginning of a chat."""
    for l in range(net.layers):
        for names in net.names(l):
            net.rounded[names[0]] = round_off(*net.weights(names))[0]
    write(first, model, net, last)
    net.rounded = {}
    m.flare(first)
    states = []
    for ids in texts:
        with m.session(len(ids)) as s:
            states.append(s.append(ids, states=len(ids))[1].reshape(len(ids), len(net.after), -1).astype('e'))
    log(sum(map(len, texts)), 'words of', len(texts), 'texts')
    every = max(1, sum(map(len, texts)) * 4 // rows)
    places = [(i, at) for i, ids in enumerate(texts) for at in range(4 + i % every, len(ids), every)]
    h = np.empty((4 * len(places), net.dim), 'f')
    h[:] = net.empty
    h[::4] = m.seen([texts[i][at] for i, at in places])

    def before(names, x):
        w, bias = net.weights(names)
        net.rounded[names[0]], lost = round_off(w, bias, *moments(x))
        log(f'{names[0]:40s} {lost:.4f} of the result is wrong')

    net.run(states, places, h, before)
    hello = m.chat([{'role': 'user', 'content': 'Hello'}])[:FIRST]
    with m.session(FIRST) as s:
        x = s.append(hello, states=FIRST)[1].reshape(FIRST, len(net.after), -1)
    known = [np.concatenate(net.past(l, x, np.arange(FIRST)), -1).transpose(1, 0, 2).reshape(FIRST, -1) for l in range(net.layers)]
    return hello, np.concatenate(known, 1)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('model')
    p.add_argument('net')
    p.add_argument('seen')
    p.add_argument('out')
    p.add_argument('texts', nargs='+')
    p.add_argument('--memory', type=float, default=0, help='limit for the engine, in GB')
    a = p.parse_args()
    if not a.out.endswith('.scout'):
        sys.exit('the file should be called NAME.scout, and lie beside NAME.zdram')
    m, net, last = zd.Model(a.model, memory=int(a.memory * 1e9)), Net(a.net), np.load(a.seen)['z'][1].astype('f')
    net.empty = m.seen([net.mask])[0]
    hello = fit(m, net, a.model, last, numbers(m, a.texts), a.out)
    write(a.out, a.model, net, last, hello=hello)
    m.flare(a.out)
    log(f'{Path(a.out).stat().st_size / 1e6:.0f} MB')
