"""Dense hybrid models (files of kind 4, format 13): one state, recurrences with the SiLU of their gates, attentions that see the whole
text, and all hidden units."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

import hybrids
import zerodram as zd
from test_engine import largest_error, tokens


class Dense(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_against_numpy(self):
        """A prompt, tokens one by one, and another prompt. With a single layer most tokens agree closely. In the others an input is
        rounded to the other side."""
        for seed, (shape, most, close) in enumerate((
                (dict(looks=(0,)), 1e-5, .6), (dict(looks=(1,)), 1e-5, .6),
                (dict(looks=(0,), twins=3, keys=1), 1e-5, .6), (dict(looks=(1,), heads=4, kv=2, head=256), 1e-5, .6),
                (dict(looks=(0, 0, 0, 1), hidden=160), .02, 0))):
            path, ids = Path(self.folder.name) / f'{seed}.zdram', tokens(seed, 200)
            m = hybrids.dense(path, seed=seed, calm=True, **shape)
            want = hybrids.DenseReference(m).run(ids)
            with self.subTest(shape=shape), zd.Model(path, 2) as model, model.session(300) as s:
                parts = [ids[:100], *([x] for x in ids[100:110]), ids[110:]]
                h = np.concatenate([zd.run([(s, x)])[0] for x in parts])
                error = largest_error(h, want)
                self.assertLess(np.median(error), most)
                self.assertGreaterEqual(np.mean(error < 1e-4), close)


if __name__ == '__main__':
    unittest.main()
