"""Files with a rough copy of a token table: the words that the engine finds with them have the scores that they have without."""
import hashlib
import importlib.util
import json
import struct
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

import hybrids
import synthetic
import zerodram as zd
from test_deep import text
from test_engine import WAYS, opened, same, tokens
from test_program import PROGRAM, TEXT

spec = importlib.util.spec_from_file_location('sieve', Path(__file__).parents[1] / 'large' / 'sieve.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
tool.log = lambda *a: None
ALL = dict(margin=(1e9, 1e9), most=(1024, 1024))  # every word goes on to the table


def states(m, seed, n):
    with m.session(n) as s:
        ids = tokens(seed, n)
        return np.concatenate([zd.run([(s, ids[i:i + 200])])[0] for i in range(0, n, 200)])


def make(path, model, m, H, scan=192, second=192, **more):
    tool.write(path, model, tool.build(tool.table(m), H, scan, second), **more)


class Copy:
    """What docs/format.md says about the file, in NumPy."""

    def __init__(self, path):
        raw = path.read_bytes()
        h = struct.unpack_from('<8sq5i10i4fi13q', raw)
        self.D, self.V, lines, *self.most = h[2:7]
        self.groups, self.allow, self.margin, place = (h[7:12], h[12:17]), h[17:19], h[19:21], h[22:]
        self.rule = h[21]
        read = lambda i, kind, n: np.frombuffer(raw, kind, n, place[i])
        self.aim, self.back = (read(i, '<f4', lines * self.D).reshape(lines, -1) for i in (0, 1))
        self.fit, self.order = read(2, '<f4', self.D), [read(i, '<u2', self.D) for i in (3, 4)]
        self.centre = [read(5 + i, '<f4', 16 * sum(n * s for n, s in zip(g, tool.SIZES))).reshape(-1, 16) for i, g in enumerate(self.groups)]
        self.scale, self.miss = ([read(i + j, '<f2', self.V).astype('f') for j in (0, 1)] for i in (7, 9))
        G = sum(self.groups[0])
        panel = read(11, 'u1', self.V * (lines + G // 2)).reshape(self.V // 32, -1)
        self.lines = panel[:, :32 * lines].reshape(-1, lines // 4, 32, 4).transpose(0, 2, 1, 3).reshape(self.V, lines).view('i1')
        both = panel[:, 32 * lines:].reshape(-1, G, 16)
        first = np.concatenate((both & 15, both >> 4), 2).transpose(0, 2, 1).reshape(self.V, G)
        G = sum(self.groups[1])
        both = read(12, 'u1', self.V * (G // 2)).reshape(self.V, -1)
        self.code = first, np.stack((both & 15, both >> 4), 2).reshape(self.V, G)

    def estimates(self, x):
        """After the first and the second look, for all words."""
        line = self.aim @ x
        y = (x - line @ self.back) * self.fit
        out, copy = [], 0
        for i in range(2):
            z, at = y[self.order[i]], 0
            for size, code in zip(np.repeat(tool.SIZES, self.groups[i]), self.code[i].T):
                copy = copy + (z[at:at + size] @ self.centre[i][at:at + size])[code]
                at += size
            out.append(self.lines @ line + self.scale[i] * copy + self.allow[i] * np.linalg.norm(y) * self.miss[i])
        return out


class Sieve(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.box.name)

    @classmethod
    def tearDownClass(cls):
        cls.box.cleanup()

    def test_same_scores(self):
        """For models of all kinds with such tables, and in every way to compute."""
        kinds = dict(compact=synthetic.compact, large=synthetic.large, deep=synthetic.deep, hybrid=hybrids.hybrid)
        for name, write in kinds.items():
            a, b = (self.folder / f'{name}.{x}' for x in ('zdram', 'sieve'))
            write(a, seed=3)
            with zd.Model(a, 2) as m:
                H = states(m, 1, 300)
                make(b, a, m, H, **ALL)
                want = [m.select(H[:n], k, False) for n in (1, 3, 16, 17) for k in (1, 40, 64, 65)]
                greedy = m.select(H[:40], 3)
            for way in WAYS:
                with self.subTest(name, way=way), opened(a, *way) as m:
                    m.sieve(b)
                    got = [m.select(H[:n], k, False) for n in (1, 3, 16, 17) for k in (1, 40, 64, 65)]
                    for x, y in zip(got, want):
                        self.assertTrue(same(x[0], y[0]) and same(x[1], y[1]))
                    self.assertTrue(same(m.select(H[:40], 3)[1], greedy[1]))  # the exact choice does not ask it

    def test_against_numpy(self):
        """The words that go on are those with the best estimates, with groups of all sizes."""
        for seed, (scan, second) in enumerate(((192, 192), (40, 24), (28, 14))):
            a, b = (self.folder / f'numpy{seed}.{x}' for x in ('zdram', 'sieve'))
            synthetic.large(a, seed=seed)
            with self.subTest(scan=scan), zd.Model(a, 2) as m:
                H = states(m, seed, 500)
                make(b, a, m, H[:400], scan, second, margin=(1e9, 1e9), most=(100, 64))
                copy = Copy(b)
                m.sieve(b)
                shared = []
                for x in H[400:]:
                    one, two = copy.estimates(x)
                    some = np.argsort(-one)[:100]
                    best = some[np.argsort(-two[some])[:64]]
                    shared.append(len(np.intersect1d(best, m.select(x, 64, False)[0])) / 64)
                self.assertGreater(np.mean(shared), .97)  # the engine rounds the first estimate to bytes

    def test_quality(self):
        """With a file as it is meant, few of the words that could be drawn are missing."""
        a, b = (self.folder / f'quality.{x}' for x in ('zdram', 'sieve'))
        synthetic.large(a, seed=5)
        with zd.Model(a, 2) as m:
            H = states(m, 5, 500)
            make(b, a, m, H[:300], 80, 80, margin=(8, 8), most=(300, 100))
            states_, chance = tool.test(m, H[300:], b)
            self.assertLess(states_, .05)
            self.assertLess(chance, 1e-3)

    def test_limited_scores(self):
        """A model that lets no score grow above a limit: the file is made from its table as it is without it, and the scores have it."""
        a, b = (self.folder / f'limit.{x}' for x in ('zdram', 'sieve'))
        synthetic.large(a, seed=4, experts=0, heads=16, ways=synthetic.GATED | synthetic.CLOSED, window=40, muse=dict(least=1e-8, cap=3., free=4))
        with zd.Model(a, 2) as m:
            H = states(m, 1, 300)
            self.assertLess(np.abs(3 * np.tanh(H @ tool.table(m).T / 3) - m.scores(H)).max(), 3e-3)
            make(b, a, m, H, **ALL)
            want = [m.select(H[:n], k, False) for n in (1, 3, 17) for k in (1, 40)]
            m.sieve(b)
            for x, y in zip([m.select(H[:n], k, False) for n in (1, 3, 17) for k in (1, 40)], want):
                self.assertTrue(same(x[0], y[0]) and same(x[1], y[1]))
            self.assertLess(max(y[1].max() for y in want), 3)

    def test_rules(self):
        """The limits in files from before version 4 belong to another rule, so the engine takes its own ones, which are those of a file made today."""
        a, b = (self.folder / f'rules.{x}' for x in ('zdram', 'sieve'))
        synthetic.large(a, seed=4)
        with zd.Model(a, 2) as m:
            H = states(m, 4, 400)
            make(b, a, m, H[:300], 28, 14)
            self.assertEqual(Copy(b).rule, 1)
            data = bytearray(b.read_bytes())
            for rule, limits in (0, (64, 64, 0., 0., 1e-3, 1e-3)), (1, (64, 64, 0., 0., 1e-3, 1e-3)), (2, None):  # with these many words are missing
                head = bytearray(data[:4096])
                struct.pack_into('<i', head, 92, rule)
                if limits:
                    struct.pack_into('<2i', head, 28, *limits[:2])
                    struct.pack_into('<4f', head, 76, *limits[2:])
                head[232:264] = bytes(32)
                head[232:264] = hashlib.sha256(head).digest()
                c = self.folder / f'rules.{rule}'  # the model has the one before in use
                c.write_bytes(head + data[4096:])
                if not limits:
                    with self.assertRaises(zd.Error):
                        m.sieve(c)
                    continue
                m.sieve(b)
                want = m.select(H[300:316], 40, False)
                m.sieve(c)
                got = m.select(H[300:316], 40, False)
                self.assertEqual(same(got[0], want[0]) and same(got[1], want[1]), rule == 0)

    def test_study(self):
        """A model of any kind without such a file makes one from the states of the words that somebody chooses."""
        kinds = dict(compact=synthetic.compact, large=synthetic.large, deep=synthetic.deep, hybrid=hybrids.hybrid)
        for name, write in kinds.items():
            a, b = (self.folder / f'study-{name}.{x}' for x in ('zdram', 'sieve'))
            write(a, seed=5)
            for memory in 0, 1 << 24:
                with self.subTest(name, memory=memory), zd.Model(a, 2, memory=memory) as m:
                    b.unlink(missing_ok=True)
                    H = states(m, 6, 400)
                    want, greedy = m.select(H[:16], 40, False), m.select(H[:16], 3)
                    m.study(b)
                    end, i = time.time() + 20, 0
                    while not m.stats()['quick'] and time.time() < end:
                        m.select(H[i % 400:i % 400 + 7], 40, False)
                        i += 7
                    self.assertTrue(m.stats()['quick'])
                    self.assertEqual(Copy(b).rule, 1)
                    ids, scores = m.select(H[:16], 40, False)
                    self.assertGreater(np.mean([np.isin(x, y).mean() for x, y in zip(want[0], ids)]), .98)
                    for r in range(16):
                        there = dict(zip(want[0][r].tolist(), want[1][r].tolist()))
                        self.assertTrue(all(there.get(w, s) == s for w, s in zip(ids[r].tolist(), scores[r].tolist())))
                    self.assertTrue(same(m.select(H[:16], 3)[1], greedy[1]))
                    m.sieve(b)  # it is an ordinary file

    def test_scout(self):
        """A network that guesses for the model finds its words with the same file. It knows only some of them, by nearly the same rows."""
        a, b, c = (self.folder / f'guess.{x}' for x in ('zdram', 'sieve', 'scout'))
        m = hybrids.hybrid(a, idle=True, seed=8)
        words = hybrids.scout(c, a, m, idle=True, seed=9)['scout']['words']
        sizes = [(n, k) for n in (1, 3, 16) for k in (1, 8, 64)]
        with zd.Model(a, 2) as big, big.scout(c) as small:
            H = states(big, 2, 500)
            make(b, a, big, H[:300], 28, 14)
            full = small.select(H[300:316], 64, False)
            greedy = small.select(H[300:340], 3)
            big.sieve(b)
            want = [small.select(H[300:300 + n], k, False) for n, k in sizes]
            ids, scores = want[-1]
            self.assertTrue(np.isin(ids, words).all() and (np.diff(scores) <= 0).all())
            same_word = ids[:, :, None] == full[0][:, None]
            self.assertGreater(same_word[:, :8].any(2).mean(), .95)
            self.assertEqual(np.abs(np.where(same_word, scores[:, :, None] - full[1][:, None], 0)).max(), 0)
            self.assertFalse(same(ids, full[0]))  # it did ask the file, which is a very small one
        for way in WAYS:
            with self.subTest(way=way), opened(a, *way) as big, big.scout(c, way[0] & ~zd.DISK) as small:
                big.sieve(b)
                for (n, k), y in zip(sizes, want):
                    x = small.select(H[300:300 + n], k, False)
                    self.assertTrue(same(x[0], y[0]) and same(x[1], y[1]))
                self.assertTrue(same(small.select(H[300:340], 3)[1], greedy[1]))

    def test_refused(self):
        a, b, c, d = (self.folder / f'refused{x}' for x in ('.zdram', '.sieve', '2.zdram', '3.sieve'))
        synthetic.large(a, seed=6)
        synthetic.large(c, seed=7)
        with zd.Model(a, 2) as m:
            H = states(m, 1, 200)
            make(b, a, m, H)
            data = b.read_bytes()
            before = m.select(H[:4], 40, False)
            for at in 30, 230, 600, 5000, len(data) - 1:
                d.write_bytes(data[:at] + bytes([data[at] ^ 16]) + data[at + 1:])
                with self.subTest(at=at), self.assertRaisesRegex(zd.Error, 'damaged'):
                    m.sieve(d)
            for wrong in data[:-100], data + b'\0', data[:100], b'':
                d.write_bytes(wrong)
                with self.subTest(size=len(wrong)), self.assertRaises(zd.Error):
                    m.sieve(d)
            with self.assertRaises(zd.Error):
                m.sieve(a)
            with self.assertRaises(zd.Error):
                m.sieve(self.folder / 'nothing')
            after = m.select(H[:4], 40, False)
            self.assertTrue(same(before[0], after[0]) and same(before[1], after[1]))
            for _ in range(3):  # the new one takes the place of the old one
                m.sieve(b)
        with zd.Model(c, 2) as m, self.assertRaisesRegex(zd.Error, 'another model'):
            m.sieve(b)

    def test_program(self):
        """The same answers with it, also beside a scout, and without it if it is damaged."""
        a, b, c = (self.folder / f'program.{x}' for x in ('zdram', 'sieve', 'scout'))
        m = hybrids.hybrid(a, seed=6, calm=True, text=text(6))
        hybrids.scout(c, a, m, calm=True)
        with zd.Model(a, 2) as x:
            make(b, a, x, states(x, 1, 200), **ALL)

        def run(q, *options):
            r = subprocess.run([PROGRAM, 'run', a, '--threads', '2', '--json', '--max-tokens', '80', '--context', '400', '--temperature', '.8', *options, q],
                               capture_output=True, timeout=100)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)['text'], r.stderr

        for i, q in enumerate(TEXT):
            for more in (), ('--no-scout',), ('--memory', '1'):
                with self.subTest(q, more=more):
                    self.assertEqual(run(q, '--seed', str(i), *more), run(q, '--seed', str(i), '--no-sieve', *more))
        want = run(TEXT[0], '--seed', '1', '--no-sieve')[0]
        data = bytearray(b.read_bytes())
        data[-1] ^= 1
        b.write_bytes(data)
        got, said = run(TEXT[0], '--seed', '1')
        self.assertEqual(got, want)
        self.assertIn(b'damaged', said)


if __name__ == '__main__':
    unittest.main()
