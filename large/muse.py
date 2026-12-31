"""Makes the file of Muse Glimmer 1.5 from the weights that Meta has published. It needs no GPU, only numpy. Everything is rounded with
a small error: about 5 bits instead of 16.

    python muse.py measure FOLDER INPUTS.npz TEXTS.npz   what the matrices of the original get when it reads some texts
    python muse.py make FOLDER OUT.zdram INPUTS.npz      the file
    python muse.py check FOLDER OUT.zdram TEXTS.npz      its answers and those of the original, for other texts

TEXTS: arrays of token numbers. Only the part for texts is used, not that for pictures. As for gpt-oss (gptoss.py), the mean of every
dimension is subtracted from what a matrix gets, and those that change more are divided by how much they do."""
import argparse
import sys
import warnings

import numpy as np

from gptoss import Original as Base
from gptoss import Weights, check, even, log, table
from zerodram.large import CLOSED, GATED, speeds, write_large

TOP, LAYER = 'model.language_model.', 'model.language_model.layers.'
MATRICES = dict(q='self_attn.q_proj', k='self_attn.k_proj', v='self_attn.v_proj', gate='self_attn.gate_proj', o='self_attn.o_proj',
                g='mlp.gate_proj', u='mlp.up_proj', d='mlp.down_proj')
NORMS = dict(n1='input_layernorm', c1='post_attention_layernorm', n2='pre_feedforward_layernorm', c2='post_feedforward_layernorm')


def shape(w):
    """The settings of the part for texts, if they are those that this file knows."""
    c = w.config['text_config']
    kinds, theta = c['layer_types'], c['rope_parameters']['rope_theta']
    free = kinds.index('full_attention') + 1
    whole = [(i + 1) % free == 0 for i in range(c['num_hidden_layers'])]  # layers that see the whole text and know no positions
    assert [k == 'full_attention' for k in kinds] == whole and c['layer_rope_theta'] == [0 if x else theta for x in whole]
    assert c['rope_parameters']['rope_type'] == 'default' and c['hidden_activation'] == 'silu'
    assert not c['attention_bias'] and not c['tie_word_embeddings']
    return c, free


def turned(hd):
    """The order of the dimensions of queries and keys: 16 cosine parts, 16 sine parts, and so on."""
    x = np.arange(hd // 2).reshape(-1, 16)
    return np.stack([x, x + hd // 2], 1).ravel()


def layer(w, i, o, seen):
    """A layer for `write_large`."""
    c = w.config['text_config']
    heads, kv, hd = (c[k] for k in ('num_attention_heads', 'num_key_value_heads', 'head_dim'))
    t = lambda n: w(f'{LAYER}{i}.{MATRICES[n]}.weight').astype('d')
    norm = {k: 1 + w(f'{LAYER}{i}.{n}.weight').astype('d') for k, n in NORMS.items()}
    (za, fa), (zo, fo), (ze, fe), (zd, fd) = (seen[f'{n}{i}'].astype('d') for n in 'aoed')
    key, value = (seen[f'{n}{i}'].astype('d') for n in 'kv')  # sizes of the dimensions [kv heads, head]
    order, m = turned(hd), []

    def matrix(names, zero, by):
        """names: (name, what its outputs are multiplied with, their order)."""
        parts = []
        for n, f, to in names:
            x = t(n)
            f = np.broadcast_to(np.ravel(f), len(x))
            parts.append(((x * by * f[:, None])[to], (x @ zero * f)[to]))
        return [np.concatenate(p) for p in zip(*parts)]
    every = lambda n: (np.arange(n)[:, None] * hd + order).ravel()
    whole = slice(None)
    x = np.arange(len(fd)).reshape(-1, 16)
    pairs = np.stack([x, x + len(fd)], 1).ravel()  # 16 gates, 16 of what they multiply, and so on
    for names, zero, by in ((('q', 1, every(heads)), ('k', 1, every(kv)), ('v', 1 / value, whole), ('gate', 1, whole)), za, fa), \
            ((('o', 1, whole),), zo, fo), ((('g', 1, whole), ('u', 1 / fd, whole)), ze, fe), ((('d', 1, whole),), zd, fd):
        x, b = matrix(names, zero, by)
        if names[0][0] == 'g':
            x, b = x[pairs], b[pairs]
        m.append((*even(x.T, o.fine), b))
    return dict(m=m, n1=norm['n1'] / fa, z1=za / fa, n2=norm['n2'] / fe, z2=ze / fe, ao=np.repeat(value, heads // kv, 0).ravel() / fo,
                zo=zo / fo, zd=zd / fd, nq=c['qk_scale_factor'] * key[:, order], nk=1 / key[:, order], c1=norm['c1'], c2=norm['c2'],
                cache=np.full((kv, 2 * hd // 64, 16), o.cache))


def first(w, o):
    """The vectors of the tokens. The original brings every one of them to the same length."""
    name = TOP + 'embed_tokens.weight'
    c, n = w.config['text_config'], w.at[name][3][0]
    by = np.concatenate([(w(name, slice(a, a + 8192)).astype('d')**2).mean(1) for a in range(0, n, 8192)])
    by = 1 / np.sqrt(by + c['rms_norm_eps'])
    size = (w(name, slice(None, None, 16)) * by[::16, None]).std(0).astype('d')
    size = np.maximum(size, .001 * np.median(size))
    *part, scale, order = table(w, name, o.first, .01, 1 / size)
    return size, (*part, scale * by[order], order)


def model(w, o, seen):
    """What `write_large` needs. seen: see `measure`."""
    (c, free), layers = shape(w), []
    for i in range(c['num_hidden_layers']):
        layers.append(layer(w, i, o, seen))
        log(f'layer {i}:', *(f'{(k.astype("d") - 1).mean():.2f}' for _, k, *_ in layers[-1]['m']), 'bits')
    last = seen['z'][1].astype('d')
    size, start = first(w, o)
    *part, scale, order = table(w, 'lm_head.weight', o.last, .5, last)
    return dict(kv=c['num_key_value_heads'], heads=c['num_attention_heads'], head=c['head_dim'], hidden=c['intermediate_size'],
                eps=c['rms_norm_eps'], speed=speeds(c['rope_parameters']['rope_theta'], c['head_dim']), ways=GATED | CLOSED,
                window=c['sliding_window'], muse=dict(least=c['post_norm_eps'], cap=c['final_logit_softcapping'], free=free), top=0,
                norm=w(TOP + 'norm.weight') / last, input=size, table=(*part, scale * c['output_multiplier'], order), first=start,
                layers=layers)


class Original(Base):
    """The model as it was published, in FP32."""

    def __init__(self, w, seen=None):
        super().__init__(w, seen)
        self.c = w.config['text_config']

    def unit(self, x, eps=None):
        return x / np.sqrt((x * x).mean(-1, keepdims=True) + (self.c['rms_norm_eps'] if eps is None else eps))

    def attention(self, i, x):
        c, t = self.c, lambda n: self.w(f'{LAYER}{i}.{MATRICES[n]}.weight').T
        T, hd, H, G = len(x), c['head_dim'], c['num_attention_heads'], c['num_key_value_heads']
        self.note('a', x)
        q, k = (self.unit((x @ t(n)).reshape(T, -1, hd)) for n in 'qk')
        q, v = q * c['qk_scale_factor'], (x @ t('v')).reshape(T, G, hd)
        if c['layer_rope_theta'][i]:
            turn = np.arange(T)[:, None, None] * speeds(c['rope_parameters']['rope_theta'], hd)
            cos, sin = np.cos(turn).astype('f'), np.sin(turn).astype('f')
            q, k = (np.concatenate([a * cos - b * sin, b * cos + a * sin], -1) for a, b in (np.split(y, 2, -1) for y in (q, k)))
        self.note('k', k)
        self.note('v', v)
        place = np.arange(T)[:, None] - np.arange(T)
        hidden = (place < 0) | (place >= c['sliding_window'] if c['layer_types'][i] == 'sliding_attention' else False)
        y = np.empty((T, H, hd), 'f')
        for h in range(H):
            s = np.where(hidden, -np.inf, q[:, h] @ k[:, h * G // H].T / hd**.5)
            s = np.exp(s - s.max(1, keepdims=True))
            y[:, h] = s / s.sum(1, keepdims=True) @ v[:, h * G // H]
        y = y.reshape(T, -1) / (1 + np.exp(-(x @ t('gate'))))
        self.note('o', y)
        return y @ t('o')

    def units(self, i, x):
        t = lambda n: self.w(f'{LAYER}{i}.{MATRICES[n]}.weight').T
        self.note('e', x)
        y = x @ t('g')
        y = y / (1 + np.exp(-y)) * (x @ t('u'))
        self.note('d', y)
        return y @ t('d')

    def run(self, texts):
        """The last states of some texts [rows, dimensions] before the scores."""
        x = [self.unit(self.w(TOP + 'embed_tokens.weight', t)) for t in texts]
        for i in range(self.c['num_hidden_layers']):
            n1, c1, n2, c2 = (1 + self.w(f'{LAYER}{i}.{n}.weight') for n in NORMS.values())
            for f, before, after in (self.attention, n1, c1), (self.units, n2, c2):
                x = [y + self.unit(f(i, self.unit(y) * before), self.c['post_norm_eps']) * after for y in x]
            self.settle(i)
        x = [self.unit(y) * self.w(TOP + 'norm.weight') for y in x]
        for y in x:
            self.note('z', y)
        self.settle()
        return x

    def scores(self, h):
        cap = self.c['final_logit_softcapping']
        return cap * np.tanh(super().scores(h) * self.c['output_multiplier'] / cap)


def measure(w, texts):
    """What the original does with some texts. a0, a1, ..: the mean of every dimension of the inputs of the attention of a layer, and how far
    they are from it. o: the same for its last matrix, e for the gates and what they multiply, d for the hidden units, z for the last
    states. k, v: the sizes of the dimensions of keys and values."""
    seen = {}
    Original(w, seen).run(texts)
    return seen


def main():
    p = argparse.ArgumentParser()
    p.add_argument('task', choices=('measure', 'make', 'check'))
    p.add_argument('folder')
    p.add_argument('file')
    p.add_argument('data')
    p.add_argument('--fine', type=float, default=.04, help='relative error of the matrices')
    p.add_argument('--last', type=float, default=.04, help='the same for the last table')
    p.add_argument('--first', type=float, default=.04, help='and for the first one')
    p.add_argument('--cache', type=int, default=8, help='bits of the numbers that the engine keeps for every token')
    p.add_argument('--positions', type=int, default=131072)
    o = p.parse_args()
    warnings.filterwarnings('ignore', '.*encountered in matmul', RuntimeWarning)  # NumPy with Apple's library: false alarms
    w = Weights(o.folder)
    with np.load(o.data) as t:
        data = {k: t[k] for k in t}
    if o.task == 'measure':
        return np.savez(o.file, **{k: v.astype('f') for k, v in measure(w, list(data.values())).items()})
    if o.task == 'check':
        return check(w, o.file, list(data.values()), list(data), Original)
    m, text, tokens = model(w, o, data), None, w.folder / 'tokenizer.json'
    if tokens.exists():
        from zerodram.text import from_openai
        text = from_openai(tokens)
    note = dict(name='Muse Glimmer 1.5 30B', license='Apache-2.0', origin='https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B')
    log(f'{o.file}: {write_large(o.file, m, (), o.positions, text, note) / 1e9:.2f} GB')


if __name__ == '__main__':
    sys.exit(main())
