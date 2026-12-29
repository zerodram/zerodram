"""The network that guesses several words at once for Muse Glimmer 1.5: meta-models/Muse-Glimmer-1.5-30B-assistant on huggingface.co (Apache 2.0),
a DFlash 2 network. This makes the file with which the engine uses it.

    flash.py MODEL.zdram NET PARTS OUT.scout ORIGINAL

NET, ORIGINAL: folders with the network and with the original of the model, or their places on huggingface.co. PARTS: the folder where
`glimmer.py run --after ..` has left what the layers of the rounded model give for some texts.

The network gets the states that the words of the text had after some layers of the model, the vector of the last word, for which there are no states yet,
and empty places after it. All places are filled in one go. In every layer they see the text and each other. Before and after the heads and the hidden
units, every place is mixed with the one before it. The table of the model gives the 16 likeliest words of every place, and the way through them
is chosen with two small tables, which say how well a word follows the one before it.

Its 2.8 billion weights get 4 bits here, in the same way as those of flare.py. src/flare.hpp has the layout of the file."""
import argparse
import struct

import numpy as np
import torch

import flare
from compress import chunks, dev, log

FIRST, LAST = flare.FIRST, flare.LAST


class Net:
    """The network. source: see Source in glimmer.py. The weights keep their 16 bits, a product has single precision. It is exact until `rounded` has
    another version of it: see `round_off`."""
    skip = 1  # places that guess nothing: that of the last word
    fixed = ()  # products that are not rounded here

    def __init__(self, source):
        c, o = source.config, source.config['dflash_config']
        self.D, self.H, self.G, self.HD, self.M = (c[k] for k in ('hidden_size', 'num_attention_heads', 'num_key_value_heads', 'head_dim', 'intermediate_size'))
        self.count, self.eps, self.window = c['num_hidden_layers'], c['rms_norm_eps'], c['sliding_window']
        self.after, self.mask, self.group, self.best = o['target_layer_ids'], o['mask_token_id'], o['conv_group_size'], o['selector_top_k']
        assert o['conv_kernel_size'] == 2 and c['hidden_act'] == 'silu' and not c['attention_bias'] and set(c['layer_types']) == {'sliding_attention'}
        self.speed = c['rope_parameters']['rope_theta']**(-torch.arange(0, self.HD, 2, dtype=torch.float64) / self.HD)
        self.t, self.rounded = {k: source(k) for k in source.at}, {}

    def names(self, l):
        """The products of a layer, in the order of the file. Those with the same inputs are one."""
        a, m = f'layers.{l}.self_attn.', f'layers.{l}.mlp.'
        return ([a + 'k_proj', a + 'v_proj'], [a + 'q_proj', a + 'k_proj', a + 'v_proj'], [a + 'o_proj'], [m + 'gate_proj', m + 'up_proj'], [m + 'down_proj'],
                [f'layers.{l}.attention_conv.kernel_projection'], [f'layers.{l}.mlp_conv.kernel_projection'])

    WHOLE, GATE = ['fc'], ['candidate_selector.hidden_projection']  # the products that no layer has

    def weights(self, names):
        return torch.cat([self.t[n + '.weight'] for n in names]).to(dev).float()

    def times(self, names, x, before=None):
        """before(names, inputs) is called first, if there is one."""
        if before:
            before(names, x)
        if names[0] not in self.rounded:
            return torch.cat([x @ self.t[n + '.weight'].to(dev).float().T for n in names], -1)
        codes, step, fit, b = (torch.as_tensor(v).to(dev) for v in self.rounded[names[0]])
        x = x * fit
        s = x.abs().amax(-1, keepdim=True) / 127 + 1e-30  # as the engine does it
        return (x / s).round() * s @ (codes.float() * step[:, None]).T + b

    def even(self, x, name):
        return x * (x.square().mean(-1, keepdim=True) + self.eps).rsqrt() * self.t[name + '.weight'].to(dev).float()

    def turn(self, x, position):
        """x [..., rows, heads, HD], position [..., rows]."""
        a = (position[..., None].double() * self.speed).float()[..., None, :].to(x.device)
        (x, y), c, s = x.chunk(2, -1), a.cos(), a.sin()
        return torch.cat([x * c - y * s, y * c + x * s], -1)

    def text(self, states, before=None):
        """What the layers see of words, from their states [rows, states * D]."""
        return self.even(self.times(self.WHOLE, states, before), 'hidden_norm')

    def mix(self, x, own, base):
        """Every place [groups, places, D] with the one before it."""
        x, own = x.unflatten(-1, (-1, self.group)), own[..., None]
        base = base.to(x.device).float().unflatten(-1, (-1, self.group))
        before = torch.cat([torch.zeros_like(x[:, :1]), x[:, :-1]], 1)
        return ((base[0] + own[:, :, 0]) * x + (base[1] + own[:, :, 1]) * before).flatten(-2)

    def keys(self, l, x, name, position):
        x = x.unflatten(-1, (-1, self.HD))
        return self.turn(self.even(x, f'layers.{l}.self_attn.{name}_norm'), position)

    def past(self, l, text, position, before=None):
        """What a layer knows of words: keys and values [rows, G, HD]."""
        k, v = self.times(self.names(l)[0], text, before).chunk(2, -1)
        return self.keys(l, k, 'k', position), v.unflatten(-1, (self.G, self.HD))

    def run(self, texts, places, h, see=lambda at: slice(0, at), before=None):
        """The last states for groups of places. texts: results of `text`. places: for every group the number of a text and the position of its last
        word. h [groups, places, D]: the vectors of these words, as the model has them before their size is changed, and of the empty places.
        see: the words of the text that a group gets."""
        n, h, A, own = h.shape[1], h.clone(), self.H * self.HD, self.G * self.HD
        position = torch.tensor([at for _, at in places])[:, None] + torch.arange(n)
        ends = np.cumsum([0] + [len(x) for x in texts])
        for l in range(self.count):
            p = f'layers.{l}.'
            _, heads, join, gates, down, first, second = self.names(l)
            k, v = self.past(l, torch.cat(texts), torch.cat([torch.arange(len(x)) for x in texts]), before)
            known = [(k[a:b], v[a:b]) for a, b in zip(ends, ends[1:])]

            def part(name, conv, inner):  # the heads, or the hidden units
                x = self.even(h, p + name)
                own, base = self.times(conv, x, before).unflatten(-1, (2, 2, -1)), self.t[conv[0].replace('kernel_projection', 'base_kernel')]
                return self.mix(inner(self.mix(x, own[:, :, 0], base[0])), own[:, :, 1], base[1])

            def attend(x):
                q, k, v = self.times(heads, x, before).split((A, own, own), -1)
                q, k, v = self.keys(l, q, 'q', position), self.keys(l, k, 'k', position), v.unflatten(-1, (self.G, self.HD))
                out = torch.empty(*x.shape[:2], self.H, self.HD, device=x.device)
                for i, (t, at) in enumerate(places):
                    a, b = (torch.cat([y[see(at)], z[i]]) for y, z in zip(known[t], (k, v)))
                    w = torch.einsum('phgd,kgd->ghpk', q[i].unflatten(1, (self.G, -1)).transpose(1, 2), a) / self.HD**.5
                    out[i] = torch.einsum('ghpk,kgd->pghd', w.softmax(-1), b).flatten(1, 2)
                return self.times(join, out.flatten(-2), before)

            def units(x):
                x = self.times(gates, x, before)
                x = torch.nn.functional.silu(x[..., :self.M]).mul_(x[..., self.M:])  # both halves leave the card before the next product is rounded
                return self.times(down, x, before)
            h = h + part('input_layernorm', first, attend)
            h = h + part('post_attention_layernorm', second, units)
        return self.even(h, 'norm')

    def likely(self, h, head):
        """The scores of the likeliest words for states [rows, D], and these words. head: the table of the model."""
        best = [(h @ head[t].to(h.device).float().T).topk(self.best) for t in chunks(len(head), 32768)]
        score, i = torch.cat([x[0] for x in best], 1).topk(self.best)
        return score, torch.cat([x[1] + t.start for x, t in zip(best, chunks(len(head), 32768))], 1).gather(1, i)

    def way(self, h, last, score, word, before=None):
        """The words that are chosen for the empty places [groups, places] after the words `last`."""
        a, b = (self.t[f'candidate_selector.{n}_codebook'].to(h.device) for n in ('predecessor', 'successor'))
        gate, out = self.times(self.GATE, h, before), []
        for i in range(h.shape[1]):
            fit = torch.einsum('gr,gkr->gk', a[last].float() * gate[:, i], b[word[:, i]].float())
            last = word[:, i].gather(1, (score[:, i] + fit).argmax(1, keepdim=True))[:, 0]
            out.append(last)
        return torch.stack(out, 1)


def near(at):
    """The words that the engine knows of a text."""
    return torch.tensor(sorted({*range(min(FIRST, at)), *range(max(0, at - LAST), at)}))


# -------------------------------------------------------------------------------------------------------------------------------- rounding
def moments(x):
    """The second moments of some rows around their mean, which a bias takes care of."""
    x = x.flatten(0, -2)
    all_, sum_, middle = 0, 0, x[:4096].float().mean(0)
    for t in chunks(len(x), 4096):
        p = x[t].float() - middle
        all_, sum_ = all_ + p.T @ p, sum_ + p.sum(0)
    mean = sum_ / len(x)
    return (all_ / len(x)).addr_(mean, mean, alpha=-1), mean + middle


def factor(m, damp):
    """An upper triangular matrix. Its transpose times it is the inverse of m, which is used up."""
    m = m.flip(0, 1)
    while True:
        m.diagonal().add_(damp)
        u, info = torch.linalg.cholesky_ex(m)
        if not info.any():
            break
        damp *= 3
    del m
    x = torch.zeros_like(u)
    for t in chunks(len(u), 4096):  # all columns at once need the memory twice
        a, b = t.start, min(t.stop, len(u))
        x[a:, a:b] = torch.linalg.solve_triangular(u[a:, a:], torch.eye(len(u) - a, b - a, device=u.device), upper=False)
    del u
    return x.flip(0, 1)


def round_off(w, *seen, damp=.01, block=128):
    """Codes from -8 to 7 for the weights w [outputs, inputs], as in flare.py: see there. seen: the moments of the inputs, or of some of them, of the
    next ones and so on; these are used up. Returns the codes with the step of every output, the factor of every input and the bias, and which part of the
    result is wrong."""
    cuts = np.cumsum([0] + [len(mean) for _, mean in seen]) if seen else [0, w.shape[1]]
    parts, mean = [slice(a, b) for a, b in zip(cuts, cuts[1:])], torch.cat([x for _, x in seen]) if seen else torch.zeros(1, device=w.device)
    fit = (w / (w.square().mean(1, keepdim=True).sqrt() + 1e-12)).square().mean(0).sqrt() + 1e-12
    if seen:
        fit = fit / (torch.cat([m.diagonal() for m, _ in seen]).sqrt() + 1e-12)
    fit = fit.sqrt()
    fit = (fit / fit.median()).clamp(1 / 32, 32)
    v = w / fit
    all_ = [m.mul_(fit[t]).mul_(fit[t, None]) for (m, _), t in zip(seen, parts)]
    g = torch.cat([m.diagonal() for m in all_]) if seen else fit.square()
    form = lambda x, y: sum(((x[:, t] @ m) * y[:, t]).sum(1) for m, t in zip(all_, parts)) if seen else (x * y) @ g
    usual = ((v.square() @ g) / g.sum()).sqrt() + 1e-30
    step, least = torch.zeros_like(usual), torch.full_like(usual, torch.inf)
    for a in np.geomspace(.18, .55, 12):
        s = (a * usual)[:, None]
        e = ((v / s).round().clamp(-8, 7) * s - v).square() @ g
        step, least = torch.where(e < least, s[:, 0], step), torch.minimum(e, least)
    q = (v / step[:, None]).round().clamp(-8, 7)
    for k, part in zip(range(len(all_)), parts):
        order, count, there = (-g[part]).argsort(), len(all_[k]), all_[k].device
        kept, m = all_[k].cpu(), [all_[k][order]]  # the hidden units of a large network leave no room for one more
        all_[k] = None
        m.append(m.pop()[:, order])
        u, t = factor(m.pop(), damp * g[part].mean()), v[:, part][:, order]
        now = torch.empty_like(t)
        for b in range(0, count, block):
            e = min(count, b + block)
            wrong = torch.empty(len(t), e - b, device=t.device)
            for i in range(b, e):
                now[:, i] = (t[:, i] / step).round().clamp(-8, 7)
                r = wrong[:, i - b] = (t[:, i] - now[:, i] * step) / u[i, i]
                t[:, i + 1:e] -= r[:, None] * u[i, i + 1:e]
            t[:, e:] -= wrong @ u[b:e, e:]
        q[:, part] = now[:, order.argsort()]
        del u, t, now
        all_[k] = kept.to(there)
    best = form(q, v) / form(q, q).clamp(min=1e-30)  # the best step for these codes
    step = torch.where((best > .5 * step) & (best < 2 * step), best, step)
    off = q * step[:, None] - v
    lost, bias = form(off, off).sum() / form(v, v).sum(), -off @ (mean * fit)
    return [q.to(torch.int8).cpu().numpy(), *(x.float().cpu().numpy() for x in (step, fit, bias))], lost.item()


# -------------------------------------------------------------------------------------------------------------------------------- the file
def write(path, model, net, empty, spot, size, first, raw, vocab, places=8, hello=None, sure=flare.SURE):
    """The file for this model. empty: the vector of an empty place. spot: for every number of a state of the model, the one of the network that it is.
    size: with what the numbers of a state are multiplied before its table. first: how long the vectors of tokens are before the model changes that. raw:
    the network means the scores of the model times this. hello: the first words of a chat, and what a conversation keeps of them."""
    f = lambda x: torch.as_tensor(x).float().cpu().numpy()
    spot, size, D, w = np.asarray(spot), f(size), net.D, lambda name: f(net.t[name + '.weight'])
    words, records = hello if hello else (np.full(FIRST, -1), np.zeros((FIRST, net.count * net.G * 2 * net.HD)))
    end = w('norm').copy()
    end[spot] *= size
    data = [f(empty), spot.astype('<i4'), net.speed.numpy().astype('<f8'), end.astype('<f4'), np.asarray(words).astype('<i4'), np.asarray(records).astype('<f2')]
    states = (np.arange(len(net.after))[:, None] * D + spot).ravel()
    data += flare.product(net.rounded[net.WHOLE[0]], order=states)
    codes, step, fit, bias = net.rounded[net.GATE[0]]
    data += [((fit[spot] / size)).astype('<f4'), step, bias, flare.pack(np.ascontiguousarray(codes[:, spot]))]
    for name in 'predecessor', 'successor':
        x = f(net.t[f'candidate_selector.{name}_codebook'])
        scale = np.abs(x).max(1) / 127 + 1e-30
        data += [scale.astype('<f4'), np.rint(x / scale[:, None]).astype('i1')]
    for l in range(net.count):
        p, names = f'layers.{l}.', net.names(l)
        data += [w(p + f'self_attn.{n}_norm') for n in 'qk'] + [w(p + 'input_layernorm'), w(p + 'post_attention_layernorm')]
        data += [f(net.t[p + f'{n}_conv.base_kernel']) for n in ('attention', 'mlp')]
        for i, x in enumerate(names):
            data += flare.product(net.rounded[x[0]], w('hidden_norm') if i == 0 else 1, i == 3)
    more = struct.pack('<4i2fif', net.HD, net.group, len(net.t['candidate_selector.predecessor_codebook'][0]), vocab, first, raw, 1 - net.skip, net.eps)
    flare.save(path, model, data, (D, net.H, net.G, net.M, net.count, places), net.after, 1., sure, b'ZDFLARE2', more, 2 * flare.PIECE)


# --------------------------------------------------------------------------------------------------------------------------------- texts
class Texts:
    """What `glimmer.py run --after` has left: some texts, and what layers of the rounded model give for them."""

    def __init__(self, folder, after):
        x = np.load(f'{folder}/after.npz')
        self.ids, self.kinds, self.spot, self.size = torch.as_tensor(x['ids']).long(), [str(k) for k in x['kinds']], x['spot'], x['size']
        self.first, self.raw, self.back = float(x['first']), float(x['raw']), torch.as_tensor(np.argsort(x['spot']))
        self.states = [torch.from_numpy(np.load(f'{folder}/after-{l}.npy', mmap_mode='c')).view(torch.bfloat16) for l in after]

    def state(self, i):
        """The states of a text [tokens, states * D], in the order of the network."""
        n = self.ids.shape[1]
        return torch.cat([x[i * n:(i + 1) * n].to(dev)[:, self.back.to(dev)] for x in self.states], 1)

    def places(self, rows, count, k):
        """About so many places in these texts."""
        n = self.ids.shape[1] - k
        every = max(1, len(rows) * (n - 4) // count)
        return [(j, at) for j in range(len(rows)) for at in range(4 + j % every, n, every)]


def start(texts, rows, places, table, mask, k):
    """What the network gets for these places. table: the vectors of all tokens."""
    ids = torch.tensor([[texts.ids[rows[j], at], *[mask] * k] for j, at in places])
    return table[ids].to(dev).float()


def fit(net, texts, rows, places, h):
    """Rounds one product after the other, each with the inputs that the rounded ones before it make."""
    parts = torch.cat([texts.state(i) for i in rows])
    net.rounded[net.WHOLE[0]], lost = round_off(net.weights(net.WHOLE), *(moments(parts[:, i * net.D:(i + 1) * net.D]) for i in range(len(net.after))))
    del parts
    log(f'{net.WHOLE[0]:45s} {lost:.4f} of the result is wrong')

    def before(names, x):
        if names[0] not in net.fixed:
            net.rounded[names[0]], lost = round_off(net.weights(names), moments(x))
            log(f'{names[0]:45s} {lost:.4f} of the result is wrong')
    known = [net.text(texts.state(i).float()) for i in rows]
    out = net.run(known, places, h, near, before)[:, net.skip:]
    before(net.GATE, out)


def judge(net, texts, rows, places, h, head):
    """How often the guesses are what the text has, up to every place. Returns the numbers for the chance of a guess: see SURE in flare.py."""
    k, known = h.shape[1] - net.skip, [net.text(texts.state(i).float()) for i in rows]
    out = net.run(known, places, h, near)[:, net.skip:]
    score, word = (x.view(len(places), k, -1) for x in net.likely(out.flatten(0, 1), head))
    ids, gate = texts.ids[rows].to(dev), net.times(net.GATE, out)
    a, b = (net.t[f'candidate_selector.{n}_codebook'].to(dev).float() for n in ('predecessor', 'successor'))
    j, at = torch.tensor(places, device=dev).T
    last, good, sure = ids[j, at], torch.ones(len(places), dtype=torch.bool, device=dev), []
    for i in range(k):
        p = (score[:, i] + torch.einsum('gr,gkr->gk', a[last] * gate[:, i], b[word[:, i]])).softmax(-1)
        chance, best = p.max(1)
        last = word[:, i].gather(1, best[:, None])[:, 0]
        x, y = torch.logit(chance.clamp(.01, .97)).double()[good], (last == ids[j, at + 1 + i])[good].double()
        w = torch.zeros(2, dtype=torch.float64, device=dev)
        A = torch.stack([torch.ones_like(x), x], 1)
        for _ in range(20):  # the log odds of a right guess
            q = (A @ w).sigmoid()
            w += torch.linalg.solve((A * (q * (1 - q))[:, None]).T @ A + 1e-3 * torch.eye(2, device=dev).double(), A.T @ (y - q) - 1e-3 * w)
        sure.append(tuple(w.tolist()))
        good &= last == ids[j, at + 1 + i]
        kinds = {n: good[torch.tensor([texts.kinds[rows[r]] == n for r, _ in places], device=dev)].float().mean().item() for n in dict.fromkeys(texts.kinds[r] for r in rows)}
        log(f'right up to place {i + 1}: {good.float().mean():.3f} |', ' '.join(f'{n} {v:.3f}' for n, v in kinds.items()))
    return sure


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0], formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('model', help='the file of the model')
    p.add_argument('net', help='the network: a folder, or its place on huggingface.co')
    p.add_argument('parts', help='the folder of glimmer.py run --after ..')
    p.add_argument('out')
    p.add_argument('original', help='the original of the model: a folder, or its place on huggingface.co')
    p.add_argument('--places', type=int, default=2000, help='places in the texts, for the rounding and for the test')
    p.add_argument('--guesses', type=int, default=7, help='words that it guesses at most')
    o = p.parse_args()
    from glimmer import HEAD, WORDS, Source
    torch.set_grad_enabled(False)
    net, source, k = Net(Source(o.net)), Source(o.original), o.guesses
    texts, table = Texts(o.parts, net.after), source(WORDS)
    empty, vocab, data = table[net.mask].float(), len(table), []
    for wanted in False, True:  # the texts for the rounding, then the tests
        rows = [i for i, x in enumerate(texts.kinds) if bool(x) == wanted]
        places = texts.places(rows, o.places, k)
        data.append((rows, places, start(texts, rows, places, table, net.mask, k)))
    del table
    fit(net, texts, *data[0])
    sure = judge(net, texts, *data[1], source(HEAD))
    # every chat begins with the same words
    ids = texts.ids[:, :FIRST]
    hello, count = max(((x, (ids == x).all(1).sum().item()) for x in ids), key=lambda x: x[1])
    known = net.text(texts.state([i for i, x in enumerate(ids) if (x == hello).all()][0])[:FIRST].float())
    past = [torch.cat(net.past(l, known, torch.arange(FIRST)), -1).flatten(1) for l in range(net.count)]
    log(f'{count} texts begin with the same {FIRST} words')
    write(o.out, o.model, net, empty, texts.spot, texts.size, texts.first, texts.raw, vocab, k + 1, (hello.numpy(), torch.cat(past, 1).cpu().numpy()), sure)


if __name__ == '__main__':
    main()
