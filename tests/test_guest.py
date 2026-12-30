"""GGUF files, opened as they are."""
import hashlib
import os
import platform
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

import guests
import zerodram as zd
from guests import BLOCKS, NAMES, SIZE, noise, weights
from zerodram.core import library


def address(a):
    return a.ctypes.data


def product(kind, data, x):
    """The products of a strip with the rows of x."""
    out = np.empty(len(x), 'f')
    library().zd_strip(kind, address(data), x.shape[1], address(x), len(x), address(out))
    return out


def extremes(rng, kind, k=512):
    """Weights and inputs whose whole numbers are as large as they can be: nothing may run over."""
    count, size = SIZE[kind]
    one = guests.fed(np.ones((1, 1, 32), 'f'))[0, 0, 0]
    for byte in 0, 0x7f, 0x80, 0xff, 0x77, 0x88, None:
        data = np.frombuffer(noise(rng, kind, k // count), 'u1').copy()
        if byte is not None:
            body = data.reshape(-1, size)[:, guests.numbers(kind)]
            data.reshape(-1, size)[:, guests.numbers(kind)] = np.full_like(body, byte)
        q = weights(kind, data.tobytes()).ravel()
        x = np.stack([np.full(k, one), np.where(q < 0, -one, one), np.where(rng.integers(0, 2, k) > 0, one, -one), one * 16192 / 16256 * np.sign(q + .5)]).astype('f')
        x[3, ::32] = one  # the others have the largest low digit, too
        yield data, x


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
                    want = guests.fed(x.reshape(4, -1, 32)).reshape(4, k) @ weights(kind, data.tobytes()).ravel()
                    size_of = np.abs(x) @ np.abs(weights(kind, data.tobytes()).ravel())
                    got = {}
                    for rows in 1, 2, 3, 4:
                        out = np.empty(rows, 'f')
                        library().zd_strip(kind, address(data), k, address(x), rows, address(out))
                        got[rows] = out
                        np.testing.assert_array_less(np.abs(out - want[:rows]), 2e-6 * size_of[:rows] + 1e-6)
                    for rows in 1, 2, 3:  # a row does not depend on the others
                        np.testing.assert_array_equal(got[rows], got[4][:rows])

    def test_extremes(self):
        rng = np.random.default_rng(4)
        for kind in BLOCKS:
            for i, (data, x) in enumerate(extremes(rng, kind)):
                with self.subTest(kind=NAMES[kind], i=i):
                    w = weights(kind, data.tobytes()).ravel()
                    want = guests.fed(x.reshape(4, -1, 32)).reshape(4, -1) @ w
                    np.testing.assert_array_less(np.abs(product(kind, data, x) - want), 2e-6 * np.abs(x) @ np.abs(w) + 1e-6)

    @staticmethod
    def digest(folder):
        """Of many products, and of a model."""
        rng, h = np.random.default_rng(5), hashlib.sha256()
        for kind in BLOCKS:
            count = SIZE[kind][0]
            for k in (256, 2816) if count == 256 else (32, 64, 96, 128, 160, 192, 224, 256, 2880):
                data = np.frombuffer(noise(rng, kind, k // count), 'u1')
                x = (rng.normal(size=(4, k)) * np.exp(rng.normal(0, 2, (4, k // 32)).repeat(32, 1))).astype('f')
                for rows in 1, 2, 3, 4:
                    h.update(product(kind, data, x[:rows]).tobytes())
            for data, x in extremes(rng, kind):
                h.update(product(kind, data, x).tobytes())
        for i, (name, more) in enumerate(Models.KINDS):
            with zd.Model(guests.small(Path(folder) / f'{os.getpid()}-{i}.gguf', name, i, **more)) as m, m.session(80) as s:
                h.update(zd.run([(s, list(range(40)))])[0].tobytes())
                h.update(zd.run([(s, [7])])[0].tobytes())
                tier = m.tier
        return f'{tier} {h.hexdigest()}'

    @unittest.skipUnless(platform.machine() in ('x86_64', 'AMD64'), 'for x86-64')
    def test_newer_cpus(self):
        """The products for AVX-VNNI and AVX-512 give the same bits, if this CPU has the instructions."""
        with tempfile.TemporaryDirectory() as folder:
            lines = [subprocess.run([sys.executable, '-c', 'import sys, test_guest as t; print(t.Strips.digest(sys.argv[1]))', folder], capture_output=True, text=True,
                                    check=True, env=dict(os.environ, ZERODRAM_CPU=name)).stdout.split() for name in ('avx2', 'avxvnni', 'avx512')]
        print('kernels:', *(x[0] for x in lines), end=' ')
        self.assertEqual(lines[0][0], 'avx2')
        self.assertEqual({x[1] for x in lines}, {lines[0][1]})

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
        zero, one = np.zeros(1024, 'f'), np.ones(1024, 'f')
        for kind in BLOCKS:  # no weights, no inputs, and numbers that are too large
            data, out = np.zeros(SIZE[kind][1] * (256 // SIZE[kind][0]), 'u1'), np.ones(256, 'f')
            for x in zero, one, one * np.float32(3e38):
                library().zd_strip(kind, address(data), 256, address(x), -1, address(out))
                self.assertTrue((out == 0).all() or x[0] > 1, NAMES[kind])
            data[:] = 255
            library().zd_strip(kind, address(data), 256, address(one), -1, address(out))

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
        """A few tokens at a time go through the blocks as they are. There the reference does the same steps. Only a number that is just between two steps can be
        rounded in the other way. The steps are so small that this does not matter much, either."""
        for i, (name, more) in enumerate(self.KINDS):
            with self.subTest(name=name, **more):
                path = guests.small(self.at / 'one.gguf', name, 7, **{**more, 'layers': 1})
                with zd.Model(path) as m, m.session(80) as s:
                    far = away(np.concatenate([zd.run([(s, self.ids[i:i + 8])])[0] for i in range(0, 70, 8)]), guests.Slow(path).run(self.ids))
                self.assertLess(np.median(far), 2e-4)
                self.assertLess(np.max(far), 2e-3)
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

    def test_at_once(self):
        """The first experts are on their way before the model is open, so the readers have to know from the start where their parts are."""
        path = guests.small(self.at / 'one.gguf', 'gpt-oss', 3, layers=2)
        with zd.Model(path) as m, m.session(8) as s:
            want = zd.run([(s, self.ids[:4])])[0]
        for _ in range(150):
            with zd.Model(path, memory=64 << 20, threads=1) as m, m.session(8) as s:
                np.testing.assert_array_equal(zd.run([(s, self.ids[:4])])[0], want)

    def test_end_of_the_file(self):
        """The last expert ends with the file, somewhere in one of our pages. A system with smaller ones, as on a Mac with an Intel processor, has no page for the rest."""
        make = lambda n: guests.small(self.at / 'end.gguf', 'qwen3moe', 3, layers=2, more={'general.description': ' ' * n})
        size = make(0).stat().st_size
        for rest in 2048, 6144, 10240, 14336:
            path = make((rest - size) % 16384)
            with self.subTest(rest=rest):
                self.assertEqual(path.stat().st_size % 16384, rest)
                got = []
                for memory in 0, 64 << 20, 1:
                    with zd.Model(path, memory=memory) as m, m.session(80) as s:
                        got.append(zd.run([(s, self.ids)])[0])
                np.testing.assert_array_equal(got[1], got[0])
                np.testing.assert_array_equal(got[2], got[0])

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
        with zd.Model(first.with_name('parts-00002-of-00003.gguf')) as m, m.session(80) as s:  # any of them names the model
            np.testing.assert_array_equal(zd.run([(s, self.ids)])[0], want)
        alone = self.at / 'alone.gguf'
        alone.write_bytes(first.read_bytes())
        with self.assertRaisesRegex(zd.Error, 'several files'):
            zd.Model(alone)
        first.with_name('parts-00003-of-00003.gguf').unlink()
        with self.assertRaisesRegex(zd.Error, 'parts-00003-of-00003.gguf'):
            zd.Model(first)

    def opened(self, path, **more):
        """What a file with something wrong in it says, or the numbers if it can be used all the same."""
        try:
            with zd.Model(path, threads=2, **more) as m, m.session(80) as s:
                h = zd.run([(s, [t % min(m.vocab, 376) for t in self.ids[:12]])])[0]
                return m.select(h[-1:], 1)[1]
        except zd.Error as e:
            return str(e)

    def test_damaged(self):
        """A file can come from anywhere. Whatever is wrong in it, it is refused with a reason, or it answers something."""
        rng, count = np.random.default_rng(11), int(os.environ.get('ZERODRAM_DAMAGE', 150))
        for i in 0, 2, 4:
            whole = self.paths[i].read_bytes()
            path, head = self.at / 'damaged.gguf', len(whole) - sum(len(x[2]) for x in guests.load(self.paths[i])[1].values())
            head = min(head, len(whole) - 1)
            for size in {0, 3, 4, 23, 24, len(whole) - 1, *rng.integers(24, len(whole), 12).tolist()}:
                path.write_bytes(whole[:size])
                with self.subTest(name=path.name, size=size):
                    self.assertIsInstance(self.opened(path), str)
            path.write_bytes(whole)
            said = set()
            with open(path, 'r+b', 0) as f:
                for _ in range(count):
                    n = int(rng.choice([1, 4, 8]))
                    at = int(rng.integers(0, head - n))
                    new = int(rng.choice([0, 1, 2, 31, 255, 1 << 31, (1 << 32) - 1, 1 << 40, 1 << 63, (1 << 64) - 1, int(rng.integers(0, 1 << 62))])) % (1 << 8 * n)
                    f.seek(at)
                    f.write(new.to_bytes(n, 'little'))
                    said.add(str(self.opened(path, memory=int(rng.integers(0, 2)))))
                    f.seek(at)
                    f.write(whole[at:at + n])
            self.assertGreater(len(said), 4)
            self.assertFalse([x for x in said if 'std::' in x or 'bad_alloc' in x])
            self.assertNotIsInstance(self.opened(path), str)

    def test_numbers(self):
        """Weights that are no numbers."""
        for i, (name, more) in enumerate(self.KINDS):
            meta, tensors = guests.load(self.paths[i])
            for part in 'output_norm', 'blk.1.attn_q', 'blk.1.attn_k', 'blk.1.ffn_gate_exps' if name != 'qwen3' else 'blk.1.ffn_gate', 'token_embd':
                kind, sizes, data = tensors[part + '.weight']
                for new in b'\x00\x00\xc0\x7f', b'\x00\x00\x80\x7f', b'\xff' * 4:  # no number, no end, and all bits
                    with self.subTest(name=name, part=part, kind=NAMES.get(kind, kind), new=new):
                        path = self.at / 'numbers.gguf'
                        guests.save(path, meta, tensors | {part + '.weight': (kind, sizes, new * (len(data) // 4) + data[len(data) // 4 * 4:])})
                        said = self.opened(path)
                        self.assertTrue(isinstance(said, str) or np.isfinite(said).all(), said)

    def test_strange(self):
        """Files that are right, but not for this program."""
        def say(more={}, name='gpt-oss', change=None, **k):
            path = guests.small(self.at / 'strange.gguf', name, 3, more=more, **k)
            if change:
                meta, tensors = guests.load(path)
                guests.save(path, meta, change(tensors))
            return self.opened(path)
        self.assertIn('llama', say({'general.architecture': 'llama'}))
        self.assertIn('blk.1.attn_k.weight', say(change=lambda t: {k: v for k, v in t.items() if k != 'blk.1.attn_k.weight'}))
        self.assertIn('blk.2.ffn_down_exps.weight', say(change=lambda t: t | {'blk.2.ffn_down_exps.weight': (17, *t['blk.2.ffn_down_exps.weight'][1:])}))
        for more in {'gpt-oss.block_count': None}, {'gpt-oss.attention.head_count': 3}, {'gpt-oss.expert_used_count': 33}, {'gpt-oss.rope.freq_base': 0.}, {'tokenizer.ggml.model': 'llama'}, \
                {'tokenizer.ggml.tokens': None}, {'gpt-oss.embedding_length': 512}, {'gpt-oss.attention.layer_norm_rms_epsilon': -1.}:
            with self.subTest(**more):
                self.assertIsInstance(say(more), str)
        self.assertIsInstance(say({'tokenizer.chat_template': '{{ messages }}'}, 'qwen3moe'), str)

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


class Choice(unittest.TestCase):
    """The likely words without a look at the whole table. It leaves the memory, and the experts have more of it."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.at = Path(cls.folder.name)
        cls.path = guests.small(cls.at / 'many.gguf', vocab=2048, experts=64, positions=2000)
        cls.ids = np.random.default_rng(6).integers(0, 376, 1300)
        with zd.Model(cls.path) as m:
            cls.states = cls.run_all(m)
        with zd.Model(cls.path, 2, memory=1) as m:
            cls.memory = m.stats()['least'] + (4 << 20)  # for some of the experts, which have 20 MB

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    @classmethod
    def run_all(cls, m):
        with m.session(1300) as s:
            return np.concatenate([zd.run([(s, cls.ids[i:i + 100])])[0] for i in range(0, 1300, 100)])

    @staticmethod
    def best(scores, count):
        order = np.lexsort((np.broadcast_to(np.arange(scores.shape[1]), scores.shape), -scores))[:, :count]
        return order, np.take_along_axis(scores, order, 1)

    def equal(self, got, want):
        np.testing.assert_array_equal(got[0], want[0])
        np.testing.assert_array_equal(got[1], want[1])

    def test_exact(self):
        """Exact choices give the words and scores of a look at everything, also for states like noise, for none at all, and for words with the same score."""
        rng = np.random.default_rng(7)
        noise_ = rng.normal(size=(12, 256)) * 10.**np.repeat([-6, 0, 6], 4)[:, None]
        noise_[3], noise_[5, 1:], noise_[7, 9] = 0, 0, 1e4
        states = np.concatenate([self.states[:30], noise_]).astype('f')
        for kind in guests.Q8_0, guests.Q4_K, guests.Q6_K, guests.Q4_0, guests.IQ4_NL, guests.F16:
            path = guests.small(self.at / 'exact.gguf', vocab=2048, dense=kind)
            meta, tensors = guests.load(path)
            kind, sizes, data = tensors['output.weight']
            rows = np.frombuffer(data, 'u1').reshape(2048, -1).copy()
            rows[[900, 40, 1700]] = rows[7]
            guests.save(path, meta, tensors | {'output.weight': (kind, sizes, rows.tobytes())})
            for threads in 1, 4:
                with self.subTest(kind=NAMES.get(kind, kind), threads=threads), zd.Model(path, threads) as m:
                    scores = m.scores(states)
                    for count in 1, 3, 40, 1000:
                        self.equal(m.select(states, count, True), self.best(scores, count))
                        self.equal(m.select(states[31], count, True), self.best(scores[31:32], count))

    def made(self, m, file, states, some=7, most=60):
        """Chooses words until the copy is in use. False: this does not happen. While all cores are busy, work in the background takes long."""
        m.study(file)
        end, i = time.time() + most, 0
        while time.time() < end and not m.stats()['quick']:
            m.select(states[i % 1200:i % 1200 + some], 40)
            i += some
        self.assertTrue(i > 1024 or not m.stats()['quick'])
        return m.stats()['quick']

    def test_study(self):
        """The program makes the rough copy by itself, always the same one, and with it all likely words are there with their scores."""
        for threads, memory, some in (1, 0, 7), (4, 0, 16), (2, 1, 5), (2, self.memory, 3):
            with self.subTest(threads=threads, memory=memory), zd.Model(self.path, threads, memory=memory) as m:
                file = self.at / 'own.sieve'
                file.unlink(missing_ok=True)
                h = self.states[1200:]
                want, exact = m.select(h, 40), m.select(h, 5, True)
                self.assertEqual(self.made(m, file, self.states, some, 3 if memory == 1 else 60), memory != 1)  # with the least memory there is none to spare
                for _ in range(2):
                    ids, scores = m.select(h, 40)
                    p = np.exp(want[1] - want[1][:, :1])
                    lost = np.array([~np.isin(a, b) for a, b in zip(want[0], ids)])
                    self.assertLess((p * lost).sum() / p.sum(), 1e-3)
                    self.assertEqual({(r, w): s for r in range(100) for w, s in zip(want[0][r], want[1][r]) if w in ids[r]},
                                     {(r, w): s for r in range(100) for w, s in zip(ids[r], scores[r]) if w in want[0][r]})
                    self.equal(m.select(h, 5, True), exact)  # the whole table is back for this
                    np.testing.assert_array_equal(self.run_all(m)[:200], self.states[:200])

    def test_same_file(self):
        """It depends only on the first states, and not on how many come at once, or on the number of threads."""
        files = []
        for threads, some in (1, 1), (4, 16), (2, 5):
            file = self.at / f'same{threads}.sieve'
            with zd.Model(self.path, threads) as m:
                m.study(file)
                for i in range(0, 1200, some):
                    m.select(self.states[i:i + some], 40)
                end = time.time() + 60
                while not file.exists() and time.time() < end:
                    time.sleep(.05)
            files.append(file.read_bytes())
        self.assertEqual(files[0], files[1])
        self.assertEqual(files[0], files[2])

    def test_again(self):
        """What is there is used at once. A damaged file, or one of another model, is made again."""
        file = self.at / 'again.sieve'
        other = guests.small(self.at / 'other.gguf', seed=9, vocab=2048)
        with zd.Model(self.path, 2, memory=self.memory) as m:
            self.assertTrue(self.made(m, file, self.states))
        good = file.read_bytes()
        with zd.Model(self.path, 2, memory=self.memory) as m:
            m.study(file)
            self.assertTrue(m.stats()['quick'])
        file.write_bytes(good[:-9] + bytes([good[-9] ^ 1]) + good[-8:])
        with zd.Model(self.path, 2, memory=self.memory) as m:
            self.assertTrue(self.made(m, file, self.states))
        self.assertEqual(file.read_bytes(), good)
        with zd.Model(other) as m:
            self.assertTrue(self.made(m, file, self.states))
        self.assertNotEqual(file.read_bytes(), good)

    def test_nowhere(self):
        """If the file cannot be written, everything stays as it was. The model can be closed at any time."""
        with zd.Model(self.path) as m:
            want = m.select(self.states[:16], 40)
            m.study(self.at / 'nothing' / 'here.sieve')
            for i in range(0, 1200, 16):
                m.select(self.states[i:i + 16], 40)
            time.sleep(1)
            self.assertFalse(m.stats()['quick'])
            for _ in range(3):
                self.equal(m.select(self.states[:16], 40), want)
        for wait in 0, .02, .1, .3:
            with self.subTest(wait=wait), zd.Model(self.path) as m:
                m.study(self.at / f'closed{wait}.sieve')
                for i in range(0, 1200, 16):
                    m.select(self.states[i:i + 16], 40)
                time.sleep(wait)


if __name__ == '__main__':
    unittest.main()
