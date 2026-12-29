"""The network that guesses several words at once for Muse Glimmer 1.5: meta-models/Muse-Glimmer-1.5-30B-assistant on huggingface.co (Apache 2.0),
a DFlash 2 network.

It gets the states that the words of the text had after some layers of the model, the vector of the last word, for which there are no states yet, and
empty places after it. All places are filled in one go. In every layer they see the text and each other. Before and after the heads and the hidden
units, every place is mixed with the one before it. The table of the model gives the 16 likeliest words of every place, and the way through them
is chosen with two small tables, which say how well a word follows the one before it."""
import torch

from compress import chunks


class Net:
    """The network as it is published. source: see Source in glimmer.py. The weights keep their 16 bits, a product has single precision."""

    def __init__(self, source):
        c, o = source.config, source.config['dflash_config']
        self.D, self.H, self.G, self.HD, self.M = (c[k] for k in ('hidden_size', 'num_attention_heads', 'num_key_value_heads', 'head_dim', 'intermediate_size'))
        self.count, self.eps, self.window = c['num_hidden_layers'], c['rms_norm_eps'], c['sliding_window']
        self.after, self.mask, self.group, self.best = o['target_layer_ids'], o['mask_token_id'], o['conv_group_size'], o['selector_top_k']
        assert o['conv_kernel_size'] == 2 and c['hidden_act'] == 'silu' and not c['attention_bias'] and set(c['layer_types']) == {'sliding_attention'}
        self.speed = c['rope_parameters']['rope_theta']**(-torch.arange(0, self.HD, 2, dtype=torch.float64) / self.HD)
        self.t = {k: source(k) for k in source.at}

    def times(self, name, x):
        return x @ self.t[name + '.weight'].float().T

    def even(self, x, name):
        return x * (x.square().mean(-1, keepdim=True) + self.eps).rsqrt() * self.t[name + '.weight'].float()

    def turn(self, x, position):
        """x [..., rows, heads, HD], position [..., rows]."""
        a = (position[..., None].double() * self.speed).float()[..., None, :]
        (x, y), c, s = x.chunk(2, -1), a.cos(), a.sin()
        return torch.cat([x * c - y * s, y * c + x * s], -1)

    def text(self, states):
        """What the layers see of words, from their states [rows, states * D]."""
        return self.even(self.times('fc', states), 'hidden_norm')

    def mix(self, x, own, base):
        """Every place [groups, places, D] with the one before it."""
        x, own = x.unflatten(-1, (-1, self.group)), own[..., None]
        base = base.float().unflatten(-1, (-1, self.group))
        before = torch.cat([torch.zeros_like(x[:, :1]), x[:, :-1]], 1)
        return ((base[0] + own[:, :, 0]) * x + (base[1] + own[:, :, 1]) * before).flatten(-2)

    def past(self, l, text, position):
        """Keys and values [rows, G, HD] of words."""
        a = f'layers.{l}.self_attn.'
        k, v = (self.times(a + n, text).unflatten(-1, (self.G, self.HD)) for n in ('k_proj', 'v_proj'))
        return self.turn(self.even(k, a + 'k_norm'), position), v

    def run(self, texts, places, h, see=lambda at: slice(0, at)):
        """The last states for groups of places. texts: results of `text`. places: for every group the number of a text and the position of its last
        word. h [groups, places, D]: the vectors of these words, as the model has them before their size is changed, and of the empty places.
        see: the words of the text that a group gets."""
        n, h = h.shape[1], h.clone()
        position = torch.tensor([at for _, at in places])[:, None] + torch.arange(n)
        for l in range(self.count):
            p = f'layers.{l}.'
            known = [self.past(l, x, torch.arange(len(x))) for x in texts]
            x = self.even(h, p + 'input_layernorm')
            own = self.times(p + 'attention_conv.kernel_projection', x).unflatten(-1, (2, 2, -1))
            x = self.mix(x, own[:, :, 0], self.t[p + 'attention_conv.base_kernel'][0])
            q = self.turn(self.even(self.times(p + 'self_attn.q_proj', x).unflatten(-1, (self.H, self.HD)), p + 'self_attn.q_norm'), position)
            k, v = self.past(l, x, position)
            out = torch.empty(*x.shape[:2], self.H, self.HD)
            for i, (t, at) in enumerate(places):
                keys, values = (torch.cat([a[see(at)], b[i]]) for a, b in zip(known[t], (k, v)))
                w = torch.einsum('phgd,kgd->ghpk', q[i].unflatten(1, (self.G, -1)).transpose(1, 2), keys) / self.HD**.5
                out[i] = torch.einsum('ghpk,kgd->pghd', w.softmax(-1), values).flatten(1, 2)
            h += self.mix(self.times(p + 'self_attn.o_proj', out.flatten(-2)), own[:, :, 1], self.t[p + 'attention_conv.base_kernel'][1])
            x = self.even(h, p + 'post_attention_layernorm')
            own = self.times(p + 'mlp_conv.kernel_projection', x).unflatten(-1, (2, 2, -1))
            x = self.mix(x, own[:, :, 0], self.t[p + 'mlp_conv.base_kernel'][0])
            x = self.times(p + 'mlp.down_proj', torch.nn.functional.silu(self.times(p + 'mlp.gate_proj', x)) * self.times(p + 'mlp.up_proj', x))
            h += self.mix(x, own[:, :, 1], self.t[p + 'mlp_conv.base_kernel'][1])
        return self.even(h, 'norm')

    def likely(self, h, head):
        """The scores of the likeliest words for states [rows, D], and these words. head: the table of the model."""
        best = [(h @ head[t].float().T).topk(self.best) for t in chunks(len(head), 32768)]
        score, i = torch.cat([x[0] for x in best], 1).topk(self.best)
        return score, torch.cat([x[1] + t.start for x, t in zip(best, chunks(len(head), 32768))], 1).gather(1, i)

    def way(self, h, last, score, word):
        """The words that are chosen for the empty places [groups, places] after the words `last`."""
        s, out = 'candidate_selector.', []
        a, b = (self.t[s + n] for n in ('predecessor_codebook', 'successor_codebook'))
        gate = self.times(s + 'hidden_projection', h)
        for i in range(h.shape[1]):
            fit = torch.einsum('gr,gkr->gk', a[last].float() * gate[:, i], b[word[:, i]].float())
            last = word[:, i].gather(1, (score[:, i] + fit).argmax(1, keepdim=True))[:, 0]
            out.append(last)
        return torch.stack(out, 1)
