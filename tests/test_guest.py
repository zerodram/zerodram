"""GGUF files, opened as they are."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

import guests
import zerodram as zd
from guests import BLOCKS, NAMES, SIZE, noise, weights
from zerodram.core import library


def address(a):
    return a.ctypes.data


class Strips(unittest.TestCase):
    """The blocks of every kind."""

    def test_weights(self):
        rng = np.random.default_rng(1)
        for kind, (count, size) in SIZE.items():
            for k in 256, 768:
                with self.subTest(kind=NAMES[kind], k=k):
                    data = np.frombuffer(noise(rng, kind, k // count), 'u1')
                    out = np.empty(k, 'f')
                    self.assertEqual(library().zd_strip(kind, address(data), k, None, 0, address(out)), k // count * size)
                    want = weights(kind, data.tobytes()).ravel()
                    self.assertGreater(np.abs(want).max(), .1)
                    np.testing.assert_allclose(out, want, rtol=1e-6, atol=1e-6)

    def test_products(self):
        rng = np.random.default_rng(2)
        for kind in BLOCKS:
            count, size = SIZE[kind]
            for k in (256, 1024) if count == 256 else (32, 64, 96, 128, 224, 256, 416, 1024):
                with self.subTest(kind=NAMES[kind], k=k):
                    data = np.frombuffer(noise(rng, kind, k // count), 'u1')
                    x = (rng.normal(size=(4, k)) * np.exp(rng.normal(0, 2, (4, k // 32)).repeat(32, 1))).astype('f')
                    x[1, :32] = 0
                    # the inputs have 8 bits
                    unit = np.abs(x).reshape(4, -1, 32).max(2) / 127
                    unit = unit.repeat(32, 1)
                    near = np.divide(x, unit, out=np.zeros(x.shape, 'd'), where=unit > 0)
                    want = (np.rint(near) * unit) @ weights(kind, data.tobytes()).ravel()
                    size_of = np.abs(x) @ np.abs(weights(kind, data.tobytes()).ravel())
                    got = {}
                    for rows in 1, 2, 3, 4:
                        out = np.empty(rows, 'f')
                        library().zd_strip(kind, address(data), k, address(x), rows, address(out))
                        got[rows] = out
                        np.testing.assert_array_less(np.abs(out - want[:rows]), 2e-6 * size_of[:rows] + 1e-6)
                    for rows in 1, 2, 3:  # a row does not depend on the others
                        np.testing.assert_array_equal(got[rows], got[4][:rows])

    def test_sizes(self):
        """Weights times sizes, as whole numbers times a unit: the unit is small, and the rounding has no direction."""
        rng = np.random.default_rng(3)
        for kind in BLOCKS:
            count, size = SIZE[kind]
            with self.subTest(kind=NAMES[kind]):
                far, usual = [], []
                for k in (256, 768, 2816) * 8 if count == 256 else (32, 96, 288, 1440, 2880) * 8:
                    data = np.frombuffer(noise(rng, kind, k // count), 'u1')
                    x = np.abs(rng.normal(size=(64, k))).max(0).astype('f')
                    x[rng.integers(0, k)] *= 20
                    out = np.empty(k, 'f')
                    self.assertEqual(library().zd_strip(kind, address(data), k, address(x), -1, address(out)), k // count * size)
                    want = weights(kind, data.tobytes()).ravel() * x.astype('d')
                    mean = np.abs(want).mean()
                    np.testing.assert_allclose(out, want, rtol=2e-3, atol=.1 * mean)
                    far.append((out - want) / mean)
                    usual.append(np.sqrt((far[-1]**2).mean()))
                self.assertLess(np.mean(usual), .025)
                self.assertLess(abs(np.concatenate(far).mean()), .003)
        zero = np.zeros(1024, 'f')
        for kind in BLOCKS:  # no weights, no inputs, and numbers that are too large
            data, out = np.zeros(SIZE[kind][1] * (256 // SIZE[kind][0]), 'u1'), np.ones(256, 'f')
            for x in zero, zero + 1, zero + np.float32(3e38):
                library().zd_strip(kind, address(data), 256, address(x), -1, address(out))
                self.assertTrue((out == 0).all() or x[0] > 1, NAMES[kind])
            data[:] = 255
            library().zd_strip(kind, address(data), 256, address(zero + 1), -1, address(out))

    def test_unknown(self):
        self.assertEqual(library().zd_strip(4, None, 256, None, 0, None), 0)
        self.assertEqual(library().zd_strip(guests.Q4_K, None, 32, None, 0, None), 0)
        self.assertEqual(library().zd_strip(guests.Q4_0, None, 48, None, 0, None), 0)


def away(got, want):
    """How far the rows are from what they should be, as a part of their size."""
    return np.sqrt(((got - want)**2).sum(1) / (want**2).sum(1))


class Models(unittest.TestCase):
    """Small models with random weights."""
    KINDS = [('gpt-oss', {}), ('gpt-oss', dict(dense=(guests.F16, guests.Q8_0), inner=guests.Q4_K, plain=guests.F16, router=guests.F16, two=False)),
             ('qwen3moe', dict(dense=(guests.Q4_K, guests.Q6_K), inner=(guests.Q4_K, guests.Q5_K, guests.Q6_K), router=guests.Q8_0)),
             ('qwen3moe', dict(dense=guests.BF16, inner=(guests.Q2_K, guests.IQ4_XS, guests.Q3_K), heads=2, kv=1, head=128, edge=64)),
             ('qwen3', dict(dense=(guests.Q4_0, guests.Q5_1), two=False)), ('qwen3', dict(dense=(guests.Q4_1, guests.IQ4_NL, guests.Q5_0)))]

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.at = Path(cls.folder.name)
        cls.paths = [guests.small(cls.at / f'{i}.gguf', name, i, **more) for i, (name, more) in enumerate(cls.KINDS)]
        cls.ids = np.random.default_rng(5).integers(0, 376, 70).tolist()
        cls.got, cls.few = [], []  # all at once, and at most eight at a time
        for p in cls.paths:
            with zd.Model(p) as m, m.session(80) as s, m.session(80) as t:
                cls.got.append(zd.run([(s, cls.ids)])[0])
                cls.few.append(np.concatenate([zd.run([(t, cls.ids[i:i + 8])])[0] for i in range(0, 70, 8)]))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_states(self):
        """A few tokens at a time go through the blocks as they are. There the reference does the same steps. A number that is just between two steps can be
        rounded in the other way, and what follows is a little different then: about as much as the rounding itself matters. With one layer this is rare, and
        the first token shows how close the calculation is."""
        for i, (name, more) in enumerate(self.KINDS):
            with self.subTest(name=name, **more):
                path = guests.small(self.at / 'one.gguf', name, 7, **{**more, 'layers': 1})
                with zd.Model(path) as m, m.session(80) as s:
                    far = away(np.concatenate([zd.run([(s, self.ids[i:i + 8])])[0] for i in range(0, 70, 8)]), guests.Slow(path).run(self.ids))
                self.assertLess(far[0], 1e-5)
                self.assertLess(np.median(far), 5e-3)
                self.assertLess(np.quantile(far, .9), 1.5e-2)
                self.assertLess(np.median(away(self.few[i], guests.Slow(self.paths[i]).run(self.ids))), .03)

    def test_many(self):
        """Many tokens at a time are multiplied with other whole numbers. Both ways have to be about as close to a calculation in which nothing is rounded."""
        for i, (name, more) in enumerate(self.KINDS):
            far = [[], []]
            for seed in range(4):
                path = guests.small(self.at / 'one.gguf', name, 50 + seed, **{**more, 'layers': 1})
                want = guests.Slow(path, exact=True).run(self.ids)
                with zd.Model(path) as m, m.session(80) as s, m.session(80) as t:
                    far[0].append(away(zd.run([(s, self.ids)])[0], want))
                    far[1].append(away(np.concatenate([zd.run([(t, self.ids[i:i + 8])])[0] for i in range(0, 70, 8)]), want))
            many, few = (np.median(np.concatenate(x)) for x in far)
            with self.subTest(name=name, many=many, few=few, **more):
                self.assertLess(many, .025)
                self.assertLess(few, .02)

    def test_ways(self):
        """The same numbers with little memory and with any number of threads. The sizes of the inputs in a pass matter only if it has more than eight tokens."""
        parts = [(0, 1), (1, 3), (3, 11), (11, 40), (40, 41), (41, 70)]
        for path, want, few in zip(self.paths, self.got, self.few):
            with zd.Model(path) as m, m.session(80) as s:
                mixed = [zd.run([(s, self.ids[a:b])])[0] for a, b in parts]
            np.testing.assert_array_equal(np.concatenate(mixed[:3]), few[:11])
            self.assertLess(np.median(away(np.concatenate(mixed), few)), .06)
            for more in dict(memory=1), dict(memory=1, threads=1), dict(threads=3), dict(memory=12 << 20, threads=2), dict(flags=zd.NEON), dict(flags=zd.SCALAR):
                with self.subTest(file=path.name, **more), zd.Model(path, **more) as m, m.session(80) as s, m.session(80) as t:
                    np.testing.assert_array_equal(zd.run([(s, self.ids)])[0], want)
                    for (a, b), x in zip(parts, mixed):
                        np.testing.assert_array_equal(zd.run([(t, self.ids[a:b])])[0], x)
                    with t.fork() as u:
                        u.rewind(41)
                        np.testing.assert_array_equal(zd.run([(u, self.ids[41:70])])[0], mixed[5])

    def test_scores(self):
        for path, h in zip(self.paths, self.got):
            with self.subTest(file=path.name), zd.Model(path) as m:
                h = h[:20]
                right, got = guests.Slow(path).scores(h.astype('d')), m.scores(h)
                np.testing.assert_allclose(got, right, atol=1e-4 * np.abs(right).max())
                order = np.argsort(-right, 1)[:, :10]
                for strict in False, True:
                    ids, scores = m.select(h, 10, strict)
                    np.testing.assert_array_equal(ids, order)
                    np.testing.assert_allclose(scores, np.take_along_axis(right, order, 1), atol=1e-4 * np.abs(right).max())

    def test_unused(self):
        """Words without weights are never chosen."""
        path = guests.small(self.at / 'odd.gguf', 'qwen3moe', vocab=390)
        with zd.Model(path) as m, m.session(80) as s:
            h = zd.run([(s, self.ids)])[0]
            self.assertEqual(m.vocab, 416)
            self.assertTrue(np.isneginf(m.scores(h)[:, 390:]).all())
            self.assertLess(m.select(h, 390)[0].max(), 390)
            with self.assertRaises(zd.Error):
                zd.run([(s, [400])])

    def test_several_files(self):
        whole = guests.small(self.at / 'whole.gguf', 'gpt-oss', 9)
        first = guests.small(self.at / 'parts', 'gpt-oss', 9, split=3)
        with zd.Model(whole) as m, m.session(80) as s:
            want = zd.run([(s, self.ids)])[0]
        for memory in 0, 1:
            with zd.Model(first, memory=memory) as m, m.session(80) as s:
                np.testing.assert_array_equal(zd.run([(s, self.ids)])[0], want)
        with self.assertRaisesRegex(zd.Error, 'first'):
            zd.Model(first.with_name('parts-00002-of-00003.gguf'))
        first.with_name('parts-00003-of-00003.gguf').unlink()
        with self.assertRaisesRegex(zd.Error, 'parts-00003-of-00003.gguf'):
            zd.Model(first)

    def test_words(self):
        texts = ' '.join(guests.SPEECH), ' the fox and  the sea', 'thee other then', ' wind out went'
        for path in self.paths[0], self.paths[2]:
            meta = guests.File(path).meta
            tokens, letters = meta['tokenizer.ggml.tokens'], {v: k for k, v in guests.characters().items()}
            number, rank = {t: i for i, t in enumerate(tokens)}, {tuple(m.split(' ')): i for i, m in enumerate(meta['tokenizer.ggml.merges'])}
            if path == self.paths[0]:  # every pair whose text is a token can become it, and a word that is a token stays whole
                rank = {(t[:i], t[i:]): number[t] for t in tokens[256:376] for i in range(1, len(t)) if t[:i] in number and t[i:] in number}
            with self.subTest(file=path.name), zd.Model(path) as m:
                for text in texts:
                    want = []
                    for word in __import__('re').findall(r' ?[a-z]+| +(?= )', text):
                        word = ''.join(letters[b] for b in word.encode())
                        want += [number[t] for t in ([word] if word in number and path == self.paths[0] else guests.join(word, rank))]
                    self.assertEqual(list(m.encode(text)), want)
                    self.assertEqual(m.decode(want), text)

    def test_chats(self):
        chat = [dict(role='system', content='be'), dict(role='user', content='go'), dict(role='assistant', content='on'), dict(role='user', content='up')]
        with zd.Model(self.paths[2]) as m:
            said = '<|im_start|>system\nbe<|im_end|>\n<|im_start|>user\ngo<|im_end|>\n<|im_start|>assistant\non<|im_end|>\n<|im_start|>user\nup<|im_end|>\n<|im_start|>assistant\n'
            self.assertEqual(list(m.chat(chat)), list(m.encode(said + '<think>\n\n</think>\n\n', True)))
        with zd.Model(self.paths[0]) as m:
            text = m.decode(m.chat(chat))
            self.assertIn('Reasoning: low', text)


if __name__ == '__main__':
    unittest.main()
