"""GGUF files, opened as they are."""
import unittest

import numpy as np

import guests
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

    def test_unknown(self):
        self.assertEqual(library().zd_strip(4, None, 256, None, 0, None), 0)
        self.assertEqual(library().zd_strip(guests.Q4_K, None, 32, None, 0, None), 0)
        self.assertEqual(library().zd_strip(guests.Q4_0, None, 48, None, 0, None), 0)


if __name__ == '__main__':
    unittest.main()
