"""The network that guesses several words at once for MiniCPM 5: openbmb/MiniCPM5-15B-A2.5B-DSpark on huggingface.co (Apache 2.0), a DSpark network.
This makes the file with which the engine uses it.

    spark.py MODEL.zdram NET STATISTICS TEXTS.npz OUT.scout

NET: a folder with the network, or its place on huggingface.co. STATISTICS: the file of `minicpm.py statistics`. TEXTS.npz: from minicpm_texts.py.

It has seven places: that of the last word, for which there are no states yet, and six empty ones after it. Each of them guesses the word after it, and
a table says how well a word follows the one before it. Otherwise the network is like that of flash.py, but it mixes no places. The states of the
model that it starts from come from the engine, which needs such a file for that. So the first one is only rounded. Its 430 million weights get 4 bits.
src/flare.hpp has the layout of the file."""
import argparse
import struct
import tempfile
from pathlib import Path

import numpy as np
import torch

import flash
import zerodram as zd
from compress import dev, log

NAMES = {'markov_head.markov_w1.weight': 'candidate_selector.predecessor_codebook', 'markov_head.markov_w2.weight': 'candidate_selector.successor_codebook'}


class Net(flash.Net):
    """The network as one of the other kind. What it does not have is there with numbers that change nothing."""
    skip = 0

    def __init__(self, source):
        c = source.config
        assert c['projector_type'] == 'dspark' and c['markov_head_type'] == 'vanilla' and c['hidden_act'] == 'silu' and not c['attention_bias'] and set(c['layer_types']) == {'full_attention'}
        self.D, self.H, self.G, self.HD, self.M = (c[k] for k in ('hidden_size', 'num_attention_heads', 'num_key_value_heads', 'head_dim', 'intermediate_size'))
        self.count, self.eps, self.words = c['num_hidden_layers'], c['rms_norm_eps'], c['block_size']
        self.after, self.mask, self.group, self.best = c['target_layer_ids'], c['mask_token_id'], self.D // 4, 16
        self.speed = c['rope_parameters']['rope_theta']**(-torch.arange(0, self.HD, 2, dtype=torch.float64) / self.HD)
        self.t = {NAMES.get(k, k): source(k) for k in source.at if not k.startswith('confidence_head.')}
        for l in range(self.count):
            for name in 'attention', 'mlp':
                self.t[f'layers.{l}.{name}_conv.base_kernel'] = torch.stack([torch.ones(2, self.D), torch.zeros(2, self.D)], 1)
        nothing = lambda n, bias: (np.zeros((n, self.D), 'i1'), np.ones(n, 'f'), np.ones(self.D, 'f'), np.full(n, bias, 'f'))
        self.fixed = {self.GATE[0]: nothing(c['markov_rank'], 1)} | {x[0]: nothing(16, 0) for l in range(self.count) for x in self.names(l)[5:]}
        self.rounded = dict(self.fixed)

    def plain(self):
        """Rounds all products without looking at their inputs."""
        for names in [self.WHOLE] + [x for l in range(self.count) for x in self.names(l)]:
            if names[0] not in self.fixed:
                self.rounded[names[0]] = flash.round_off(self.weights(names))[0]


class Texts:
    """Some texts [rows, tokens], and what the layers of the model give for them, as the engine has it. spot: for every number of its states the one of the
    original that it is. size: with what they are multiplied before the table."""

    def __init__(self, m, ids, kinds, spot, size):
        self.m, self.ids, self.kinds, self.spot, self.size, self.first, self.raw = m, torch.as_tensor(ids).long(), list(kinds), np.asarray(spot), np.asarray(size), 1., 1.
        self.back, self.known = torch.as_tensor(np.argsort(self.spot)), {}

    def state(self, i):
        """The states of a text [tokens, states * D], in the order of the network."""
        if i not in self.known:
            ids = self.ids[i].numpy()
            with self.m.session(len(ids)) as s:
                x = torch.from_numpy(s.append(ids, states=len(ids))[1]).view(len(ids), -1, len(self.spot))
            self.known[i] = x[:, :, self.back].flatten(1).bfloat16()
        return self.known[i].to(dev)

    places = flash.Texts.places


def sizes(model, last):
    """With what the numbers of a state are multiplied before the table of this model. last: the weights of its last norm in the order of the file, which
    are not for the states of a network that has its own."""
    with open(model, 'rb') as f:
        h = struct.unpack('<8s12qq2f10q2f2i32s', f.read(248))
        f.seek(h[18])
        return np.frombuffer(f.read(4 * h[5]), '<f4') / last


def start(net, m, texts, rows, places, k, empty):
    """What the network gets for these places: the vector of the last word, and empty places. empty: the vector of one, in its own order."""
    h = empty.repeat(len(places), k, 1)
    h[:, 0] = torch.from_numpy(m.seen([texts.ids[rows[j], at].item() for j, at in places]))[:, texts.back]
    return h.to(dev)


def make(m, model, net, texts, out, count, tests, vocab, empty, head):
    """Rounds the network for these texts, writes its file and says how good it is. tests: from there on the texts are tests. count: places in each part."""
    net.plain()
    flash.write(out, model, net, empty, texts.spot, texts.size, texts.first, texts.raw, vocab, net.words)
    m.flare(out)
    net.rounded, k = dict(net.fixed), net.words
    for rows in range(tests), range(tests, len(texts.ids)):
        rows = list(rows)
        places = texts.places(rows, count, k)
        h = start(net, m, texts, rows, places, k, empty)
        if rows[0] == 0:
            flash.fit(net, texts, rows, places, h)
            texts.known.clear()
        else:
            sure = flash.judge(net, texts, rows, places, h, head)
    flash.write(out, model, net, empty, texts.spot, texts.size, texts.first, texts.raw, vocab, net.words, sure=sure)
    m.flare(out)
    return sure


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0], formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('model', help='the file of the model')
    p.add_argument('net', help='the network: a folder, or its place on huggingface.co')
    p.add_argument('statistics', help='the file of minicpm.py statistics')
    p.add_argument('texts', help='the file of minicpm_texts.py')
    p.add_argument('out')
    p.add_argument('original', help='the original of the model: a folder, or its place on huggingface.co')
    p.add_argument('--rows', type=int, default=48, help='texts for the rounding')
    p.add_argument('--places', type=int, default=6000, help='places in the texts, for the rounding and for the test')
    o = p.parse_args()
    from glimmer import Source
    from zerodram.text import from_minicpm
    torch.set_grad_enabled(False)
    net, source, x = Net(Source(o.net)), Source(o.original), np.load(o.texts)
    with tempfile.TemporaryDirectory() as folder:  # the tokens have other numbers in the file of the model
        for name in 'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja':
            Path(folder, name).write_bytes(source.read(name))
        new = from_minicpm(folder + '/tokenizer.json')[1]
    spot = torch.load(o.statistics, map_location='cpu', mmap=True)['resid'].numpy()
    ids, kinds = np.concatenate([x['train'][:o.rows], x['test']]), [*x['kinds'][:o.rows], *x['names']]
    table, last = source('model.embed_tokens.weight'), source('model.norm.weight').float().numpy()[spot]
    head = source('lm_head.weight')[torch.as_tensor(np.argsort(new))]
    with zd.Model(o.model) as m:
        make(m, o.model, net, Texts(m, new[ids], kinds, spot, sizes(o.model, last)), o.out, o.places, o.rows, len(table), table[net.mask].float(), head)


if __name__ == '__main__':
    main()
