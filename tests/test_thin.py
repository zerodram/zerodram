"""Fine-tuned models that are another one and thin changes of its attention, see src/thin.hpp."""
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import hybrids
import zerodram as zd
from test_deep import history
from test_engine import WAYS, largest_error, opened, same, tokens
from zerodram.large import write_thin


class ThinReference(hybrids.HybridReference):
    def __init__(self, m, parts):
        super().__init__(m)
        self.more = {id(l['m'][3 + j]): p for l, both in zip(m['layers'], parts) for j, p in enumerate(both) if p}

    def product(self, x, matrix):
        y = super().product(x, matrix)
        if id(matrix) not in self.more:
            return y
        D, U, base = self.more[id(matrix)]
        return y + (x @ D.astype('d') + base) @ U.astype('d')


class Thin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder, cls.models = tempfile.TemporaryDirectory(), {}
        cls.path = Path(cls.folder.name)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def model(self, size=.3, rank=32, some=lambda l, j: True, **shape):
        """The file of the original, that of the fine-tuned one, and what both have."""
        key = str(sorted(shape.items()))
        if key not in self.models:
            path = self.path / f'{len(self.models)}.zdram'
            self.models[key] = path, hybrids.hybrid(path, **shape)
        path, m = self.models[key]
        thin = self.path / f'{path.stem}-{rank}-{size}.thin.zdram'
        parts = hybrids.changes(thin, path, m, size, rank, some)
        return path, thin, m, parts

    def test_against_numpy(self):
        for seed, shape in enumerate((dict(looks=(0,), grams=0, twins=3), dict(looks=(1,), grams=0, heads=4, kv=2, head=64), dict(looks=(0,), place=0, dim=160))):
            path, thin, m, parts = self.model(rank=64, seed=seed, share=.2, calm=True, **shape)
            ids = tokens(seed, 200)
            want, other = ThinReference(m, parts).run(ids), hybrids.HybridReference(m).run(ids)
            with self.subTest(shape=shape), zd.Model(thin, 2) as t, t.session(300) as s:
                h = np.concatenate([zd.run([(s, x)])[0] for x in (ids[:110], ids[110:])])
                error = largest_error(h, want)
                self.assertLess(np.median(error), 2e-5)
                self.assertGreater(np.mean(error < 1e-4), .5)
                self.assertGreater(np.median(largest_error(h, other)), .02)

    def test_same_bits(self):
        path, thin, *_ = self.model(seed=9, positions=2048)
        ids = tokens(9, 700)
        with zd.Model(thin, 3) as m, m.session(700) as s, zd.Model(path, 3) as o, o.session(700) as u:
            want = np.concatenate([zd.run([(s, ids[i:i + 100])])[0] for i in range(0, 700, 100)])
            self.assertFalse(same(want[:100], zd.run([(u, ids[:100])])[0]))
        for number, way in enumerate(WAYS):
            with self.subTest(way=way), opened(thin, *way) as m:
                history(self, m, ids, want, np.random.default_rng(number), 2 if way[2] else 5)

    def test_some_matrices(self):
        """Matrices without changes give what the original gives, and so does a change of nothing."""
        ids = tokens(3, 90)
        for size, some in (0, lambda l, j: True), (1, lambda l, j: False):
            path, thin, *_ = self.model(size, some=some, seed=9, positions=2048)
            with self.subTest(size=size), zd.Model(thin, 2) as m, m.session(100) as s, zd.Model(path, 2) as o, o.session(100) as u:
                self.assertTrue(np.array_equal(zd.run([(s, ids)])[0], zd.run([(u, ids)])[0]))

    def test_wrong_files(self):
        path, thin, m, _ = self.model(seed=9, positions=2048)
        good, bad = thin.read_bytes(), self.path / 'bad.zdram'
        for at in 100, 300, 5000, len(good) - 200:
            bad.write_bytes(good[:at] + bytes([good[at] ^ 1]) + good[at + 1:])
            with self.subTest(at=at), self.assertRaisesRegex(zd.Error, 'damaged|needs'):
                zd.Model(bad)
        for least in 1e12, 1e30:  # nonsense, but no reason to crash
            changes = [[(np.ones((x[0].shape[0], 32)), np.ones((32, x[0].shape[1])), np.full(32, least)) for x in l['m'][3:5]] for l in m['layers']]
            write_thin(bad, path, changes)
            for rows in 1, 200:
                with self.subTest(least=least, rows=rows), zd.Model(bad, 2) as t, t.session(300) as s, self.assertRaisesRegex(zd.Error, 'nonfinite'):
                    for i in range(0, 200, rows):
                        zd.run([(s, tokens(1, 200)[i:i + rows])])
        bad.write_bytes(good[:-64])
        with self.assertRaisesRegex(zd.Error, 'damaged'):
            zd.Model(bad)
        with tempfile.TemporaryDirectory() as other:
            alone = Path(other) / thin.name
            alone.write_bytes(good)
            with self.assertRaisesRegex(zd.Error, f'needs {path.name}'):
                zd.Model(alone)
            hybrids.hybrid(Path(other) / path.name, 10, positions=2048)
            with self.assertRaisesRegex(zd.Error, 'another model'):
                zd.Model(alone)
            shutil.copy(thin, Path(other) / path.name)  # it changes itself
            with self.assertRaises(zd.Error):
                zd.Model(alone)


if __name__ == '__main__':
    unittest.main()
