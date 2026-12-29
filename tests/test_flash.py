"""The small file that guesses several words at once, with a network of the second kind (large/flash.py, large/spark.py). These tests need torch, which the
others do not need."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import synthetic
import zerodram as zd
from test_deep import text
from test_engine import VOCAB, largest_error, same, tokens
from test_program import PROGRAM, TEXT

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'large'))
try:
    import torch

    import flash
    import spark
except ImportError:
    torch = None

MINI = dict(heads=8, layers=5, ways=synthetic.RAW | synthetic.GATED | synthetic.SIGMOIDS, muse=dict(scale=3.66))
MUSE = dict(experts=0, heads=16, layers=5, ways=synthetic.GATED | synthetic.CLOSED, window=40, muse=dict(least=1e-8, cap=3., free=4))


class Source:
    """A network with random weights, as the other Source in glimmer.py reads it. size: how large what its layers and its tables add is."""

    def __init__(self, seed, dim, after=(0, 1), layers=2, heads=4, kv=2, head=128, hidden=96, group=16, rank=32, size=1., vocab=VOCAB):
        rng = np.random.default_rng(seed)
        noise = lambda *s: torch.tensor(rng.normal(size=s), dtype=torch.float)
        near, matrix = lambda *s: torch.exp(.2 * noise(*s)), lambda k, n, size=1.: size * noise(n, k) / k**.5
        self.config = dict(hidden_size=dim, num_attention_heads=heads, num_key_value_heads=kv, head_dim=head, intermediate_size=hidden, num_hidden_layers=layers, rms_norm_eps=1e-5,
                           sliding_window=2048, hidden_act='silu', attention_bias=False, layer_types=['sliding_attention'] * layers, rope_parameters=dict(rope_theta=5e5),
                           dflash_config=dict(target_layer_ids=list(after), mask_token_id=5, conv_group_size=group, conv_kernel_size=2, selector_top_k=16))
        self.t = t = {'fc.weight': matrix(len(after) * dim, dim), 'hidden_norm.weight': near(dim), 'norm.weight': near(dim)}
        t['candidate_selector.hidden_projection.weight'] = matrix(dim, rank)
        for name in 'predecessor', 'successor':
            t[f'candidate_selector.{name}_codebook'] = size * noise(vocab, rank) / rank**.25
        for l in range(layers):
            p = f'layers.{l}.'
            for name, k, n, by in (('self_attn.q', dim, heads * head, 1), ('self_attn.k', dim, kv * head, 1), ('self_attn.v', dim, kv * head, 1), ('self_attn.o', heads * head, dim, size),
                                   ('mlp.gate', dim, hidden, 1), ('mlp.up', dim, hidden, 1), ('mlp.down', hidden, dim, size)):
                t[f'{p}{name}_proj.weight'] = matrix(k, n, by)
            for name, n in ('self_attn.q', head), ('self_attn.k', head), ('input_layer', dim), ('post_attention_layer', dim):
                t[p + name + ('norm' if 'layer' in name else '_norm') + '.weight'] = near(n)
            for name in 'attention', 'mlp':
                t[f'{p}{name}_conv.kernel_projection.weight'] = matrix(dim, 4 * dim // group, .3)
                t[f'{p}{name}_conv.base_kernel'] = torch.stack([near(2, dim), .3 * noise(2, dim)], 1)
        self.at = dict.fromkeys(t)

    def __call__(self, name):
        return self.t[name]


class Sparks(Source):
    """The same for a network of the kind DSpark, with the names that the published one has."""

    def __init__(self, seed, dim, rank=32, **shape):
        super().__init__(seed, dim, rank=rank, **shape)
        c, t = self.config, self.t
        o = c.pop('dflash_config')
        c |= dict(layer_types=['full_attention'] * c['num_hidden_layers'], rms_norm_eps=1e-6, projector_type='dspark', markov_head_type='vanilla', markov_rank=rank, block_size=7,
                  target_layer_ids=o['target_layer_ids'], mask_token_id=o['mask_token_id'])
        first, second = (t[f'candidate_selector.{n}_codebook'] for n in ('predecessor', 'successor'))
        for k in [k for k in t if 'conv' in k or 'selector' in k]:
            del t[k]
        t |= {'markov_head.markov_w1.weight': first, 'markov_head.markov_w2.weight': second, 'confidence_head.proj.weight': torch.ones(1, dim + rank), 'confidence_head.proj.bias': torch.ones(1)}
        self.at = dict.fromkeys(t)


def published(n, known, last, rows):
    """The states of such a network as the published program computes them, with the products of `n`. known [words, states * dim]: the first words of a text,
    and `last` is the vector of the next one."""
    at, group, eye = len(known), n.H // n.G, torch.nn.functional
    norm = lambda x, name: x * n.t[name + '.weight'] / (x.pow(2).mean(-1, keepdim=True) + 1e-6).sqrt()

    def heads(x, count, name=None, position=None):  # [heads, words, numbers of a head]
        x = x.view(len(x), count, n.HD)
        if name:  # normalised, and every pair of numbers is turned
            x = norm(x, name)
            a = (position[:, None].double() * n.speed).float()[:, None]
            c, s = torch.cat([a, a], -1).cos(), torch.cat([a, a], -1).sin()
            x = x * c + torch.cat([-x[..., n.HD // 2:], x[..., :n.HD // 2]], -1) * s
        return x.transpose(0, 1)
    see, here = flash.near(at), torch.arange(at, at + rows)
    text, h = norm(n.times(['fc'], known), 'hidden_norm')[see], torch.stack([last, *[n.empty] * (rows - 1)])
    for l in range(n.count):
        p = f'layers.{l}.'
        both, all_, join, gates, down = n.names(l)[:5]
        old_k, old_v = n.times(both, text).split(n.G * n.HD, -1)
        q, k, v = n.times(all_, norm(h, p + 'input_layernorm')).split((n.H * n.HD, n.G * n.HD, n.G * n.HD), -1)
        k = torch.cat([heads(old_k, n.G, p + 'self_attn.k_norm', see), heads(k, n.G, p + 'self_attn.k_norm', here)], 1)
        v = torch.cat([heads(old_v, n.G), heads(v, n.G)], 1)
        o = eye.scaled_dot_product_attention(heads(q, n.H, p + 'self_attn.q_norm', here), k.repeat_interleave(group, 0), v.repeat_interleave(group, 0))
        h = h + n.times(join, o.transpose(0, 1).flatten(1))
        g, u = n.times(gates, norm(h, p + 'post_attention_layernorm')).split(n.M, -1)
        h = h + n.times(down, eye.silu(g) * u)
    return norm(h, 'norm')


@unittest.skipUnless(torch, 'needs torch')
class Flash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        torch.set_grad_enabled(False)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()
        torch.set_grad_enabled(True)

    def pair(self, name, seed=1, net={}, change=None, second=False, **shape):
        """A model, and a network that has other numbers for what is in its states. second: one of the kind DSpark."""
        a, b = (Path(self.folder.name) / f'{name}.{x}' for x in ('zdram', 'scout'))
        m, rng = synthetic.large(a, seed=seed, calm=True, **dict(layers=3) | shape), np.random.default_rng(seed)
        dim = len(m['norm'])
        n = spark.Net(Sparks(seed, dim, **net)) if second else flash.Net(Source(seed, dim, **net))
        n.empty, n.spot, n.size, n.first, n.raw = torch.tensor(rng.normal(size=dim), dtype=torch.float), rng.permutation(dim), np.exp(.3 * rng.normal(size=dim)), .5, 1.7
        n.cap = (shape.get('muse') or {}).get('cap', 0)
        for names in [n.WHOLE, n.GATE] + [x for l in range(n.count) for x in n.names(l)]:
            if names[0] not in n.fixed:
                n.rounded[names[0]] = flash.round_off(n.weights(names))[0]
        if change:
            change(n, a)
        flash.write(b, a, n, n.empty, n.spot, n.size, n.first, n.raw, VOCAB, 7 + n.skip)
        return a, b, n

    def test_against_the_original(self):
        """Its states, for texts that are shorter and longer than what it knows of them, and the way through the best words."""
        for seed, (shape, net) in enumerate(((dict(), dict()), (MUSE, dict(layers=3, heads=8, kv=1, hidden=128, after=[1, 2, 3], group=16)), (dict(dim=256), dict(head=64, after=[1])))):
            a, b, n = self.pair(f'original{seed}', seed, net=net, **shape)
            ids, back = tokens(seed, 330), torch.tensor(np.argsort(n.spot))
            with zd.Model(a, 3) as m:
                m.flare(b)
                with m.session(400) as s:
                    states = []
                    for start, end in ((0, 3), (3, 41), (41, 290), (290, 329)):
                        states.append(np.reshape(s.append(ids[start:end], states=end - start)[1], (end - start, len(n.after), -1)))
                        known = n.text(torch.tensor(np.concatenate(states))[:, :, back].flatten(1))
                        for count in 1, 4, 7:
                            h = n.empty.repeat(count + 1, 1)
                            h[0] = n.first * torch.tensor(m.seen([ids[end]])[0])[back]
                            want = n.run([known], [(0, end)], h[None], flash.near)[:, 1:]
                            got = s.ahead(ids[end], count)
                            self.assertEqual(got.shape, want[0].shape)
                            self.assertLess(largest_error(got, want[0][:, n.spot].numpy() * n.size).max(), .08)  # its inputs have 8 bits
                            word, score = m.select(got, 16)
                            real = np.arctanh(np.minimum(score / n.cap, .999999)) * n.cap if n.cap else score
                            way = n.way(torch.tensor(got / n.size, dtype=torch.float)[:, back][None], torch.tensor([ids[end]]), torch.tensor(real * n.raw)[None], torch.tensor(word.astype('i8'))[None])
                            last, found = ids[end], []
                            for i in range(count):
                                t, v = m.follow(got[i], last, word[i], score[i])
                                self.assertEqual(sorted(t), sorted(word[i]))
                                self.assertTrue((np.diff(v) <= 0).all())
                                last = t[0]
                                found.append(last)
                            self.assertEqual(found, way[0].tolist())
                    with self.assertRaises(zd.Error):
                        s.ahead(7, 8)
                    with self.assertRaises(zd.Error):
                        m.follow(got[0], VOCAB, word[0], score[0])

    def test_places_that_guess_the_next_word(self):
        """A network of the kind DSpark: its states as the published program has them, and how its tables change the order of the words."""
        for seed, (shape, net) in enumerate(((dict(), dict()), (MINI, dict(layers=3, heads=8, kv=1, hidden=128, after=[1, 2, 3])))):
            a, b, n = self.pair(f'spark{seed}', seed, net=net, second=True, **shape)
            ids, back = tokens(seed, 300), torch.tensor(np.argsort(n.spot))
            before, after = (n.t[f'candidate_selector.{x}_codebook'].numpy() for x in ('predecessor', 'successor'))
            with zd.Model(a, 3) as m:
                m.flare(b)
                with m.session(400) as s:
                    states = []
                    for start, end in ((0, 5), (5, 290)):
                        states.append(np.reshape(s.append(ids[start:end], states=end - start)[1], (end - start, len(n.after), -1)))
                        known = torch.tensor(np.concatenate(states))[:, :, back].flatten(1)
                        for count in 1, 4, 7:
                            want = published(n, known, n.first * torch.tensor(m.seen([ids[end]])[0])[back], count)
                            got = s.ahead(ids[end], count)
                            self.assertLess(largest_error(got, want[:, n.spot].numpy() * n.size).max(), .08)  # its inputs have 8 bits
                        word, score = m.select(got, 16)
                        for i in range(count):
                            t, v = m.follow(got[i], ids[i], word[i], score[i])
                            real = dict(zip(word[i], score[i] * n.raw + after[word[i]] @ before[ids[i]]))
                            np.testing.assert_allclose(v, [real[x] for x in t], atol=.02 * np.abs(v).max())
                            self.assertTrue((np.diff(v) <= 0).all())
                    with self.assertRaises(zd.Error):
                        s.ahead(7, 8)

    def test_states_of_the_engine(self):
        """The converter for such a network, which gets the states of the texts from the engine."""
        a, b, n = self.pair('made', 5, net=dict(size=.3), second=True, **MINI)
        n.empty, n.t = n.empty.float(), {k: v.float() for k, v in n.t.items()}
        ids = np.stack([tokens(i, 120) for i in range(6)])
        with zd.Model(a) as m:
            texts = spark.Texts(m, ids, [''] * 4 + ['one', 'two'], n.spot, spark.sizes(a, 1))
            head = torch.randn(VOCAB, n.D)
            sure = spark.make(m, a, n, texts, b, 100, 4, VOCAB, n.empty, head)
            self.assertEqual(len(sure), 7)
            with m.session(100) as s:
                s.append(ids[0, :90])
                got = s.ahead(ids[0, 90], 7)
            want = published(n, texts.state(0)[:90].float(), torch.tensor(m.seen([ids[0, 90]])[0])[texts.back], 7)
            self.assertLess(largest_error(got, want[:, n.spot].numpy() * texts.size).max(), .08)

    def test_histories(self):
        """What it knows of a conversation is what the conversation has now, however it came to that."""
        a, b, _ = self.pair('histories', **MUSE)
        ids, other = tokens(1, 200), tokens(2, 200)
        with zd.Model(a, 4) as m:
            m.flare(b)

            def fresh(x):
                with m.session(300) as s:
                    for i in x[:-1]:
                        s.append([i])
                    return s.ahead(x[-1])
            with m.session(300) as s:
                s.append(ids[:90])
                self.assertTrue(same(s.ahead(ids[90]), fresh(ids[:91])))
                with s.fork() as t:
                    t.append(other[:20])
                    s.append(ids[90:140])
                    self.assertTrue(same(t.ahead(7), fresh(np.r_[ids[:90], other[:20], 7])))
                self.assertTrue(same(s.ahead(7), fresh(np.r_[ids[:140], 7])))
                s.rewind(35)
                self.assertTrue(same(s.ahead(7), fresh(np.r_[ids[:35], 7])))
                s.tree(np.r_[other[11:14], ids[1:4]], [-1, 0, 1, 0, 3, 3])  # two ways, and one of them is kept
                s.keep([0, 3, 5])
                self.assertTrue(same(s.ahead(7), fresh(np.r_[ids[:35], other[11], ids[[1, 3]], 7])))

    def test_refused(self):
        a, b, _ = self.pair('one', 1)
        with zd.Model(a) as m:
            good, bad = b.read_bytes(), b.with_name('bad.scout')
            for data in good[:-64], good + bytes(64), *(good[:i] + bytes([good[i] ^ 1]) + good[i + 1:] for i in (9, 40, 242, 246, 250, 254, 260, 600, 5000, len(good) - 70)):
                bad.write_bytes(data)
                with self.assertRaises(zd.Error):
                    m.flare(bad)
            m.flare(b)

    def test_answers(self):
        """The same with it. One network knows nothing. The other one is right when no chance is involved: its model says one word again and again."""
        def right(n, model):
            with zd.Model(model) as m, m.session(300) as s:
                state = s.append(m.chat([dict(role='user', content=TEXT[0])]))
            n.empty[n.spot], n.size = torch.tensor(state, dtype=torch.float), np.ones(n.D)
            n.t['norm.weight'] = torch.ones(n.D)
        a, _, _ = self.pair('random', 3, text=text(3), **MUSE)
        c, _, _ = self.pair('right', 4, dict(size=1e-4), right, text=text(4), after=np.arange(VOCAB))
        d, _, _ = self.pair('spark', 5, dict(size=1e-4), right, True, text=text(4), after=np.arange(VOCAB), **MINI)

        def answer(model, question, *options):
            r = subprocess.run([PROGRAM, 'run', model, '--threads', '2', '--json', '--max-tokens', '90', '--context', '500', *options, question], capture_output=True, timeout=100)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn(b'scout', r.stderr)
            return json.loads(r.stdout)
        for model in a, c, d:
            tried, good = [0, 0], [0, 0]
            for i, q in enumerate(TEXT[:4]):
                options = '--temperature', ('.8', '0')[i % 2], '--seed', str(i)
                want, got = answer(model, q, *options, '--no-scout'), answer(model, q, *options)
                with self.subTest(model=model.name, question=q):
                    self.assertEqual(*([r[k] for k in ('text', 'state', 'tokens')] for r in (got, want)))
                    tried[i % 2] += got['drafted']
                    good[i % 2] += got['drafted_right']
            self.assertGreater(min(tried), 5)
            if model != a:
                self.assertEqual(good[1], tried[1])

    def test_rounding(self):
        """With the moments of the inputs less of the result is wrong, and the torch program does the same as the other one."""
        rng = np.random.default_rng(1)
        x = (rng.normal(size=(2000, 24)) @ rng.normal(size=(24, 64)) + .3 * rng.normal(size=(2000, 64)) + 1).astype('f')
        w, first = rng.normal(size=(48, 64)).astype('f'), flash.flare
        m, mean = flash.moments(torch.tensor(x))
        real = lambda r: float((((x * r[2]) @ (r[0] * r[1][:, None]).T + r[3] - x @ w.T)**2).mean() / (x @ w.T).var(0).mean())
        parts = [flash.moments(torch.tensor(x[:, t])) for t in (slice(0, 40), slice(40, 64))]
        plain, fitted, theirs = flash.round_off(torch.tensor(w))[0], flash.round_off(torch.tensor(w), (m, mean)), first.round_off(w, np.zeros(48, 'f'), *first.moments(x))
        self.assertLess(real(fitted[0]), .5 * real(plain))
        self.assertLess(real(flash.round_off(torch.tensor(w), *parts)[0]), .7 * real(plain))
        self.assertAlmostEqual(real(fitted[0]) / real(theirs[0]), 1, delta=.05)
        self.assertAlmostEqual(real(fitted[0]) / fitted[1], 1, delta=.05)


if __name__ == '__main__':
    unittest.main()
