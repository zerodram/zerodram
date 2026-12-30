"""The offline part: rounding with a price for bits, and the two ways to pack the blocks."""
import ctypes as C
import unittest

import numpy as np

from zerodram.core import library
from zerodram.large import blocks

K, N = 256, 96  # inputs, columns


def address(a):
    return a.ctypes.data_as(C.c_void_p)


def problem(seed):
    """Weights with some large ones, inputs that depend on each other, and the factor that the rounding wants."""
    rng = np.random.default_rng(seed)
    w = rng.standard_t(5, (K, N)).astype('f') * np.exp(rng.normal(0, .5, N)).astype('f')
    x = rng.normal(size=(2000, K)) * np.exp(rng.normal(0, .7, K)) @ np.linalg.qr(rng.normal(size=(K, K)))[0]
    m = x.T @ x / len(x) + 1e-3 * np.eye(K)
    r = m[::-1, ::-1]
    u = np.ascontiguousarray(np.triu(np.linalg.inv(np.linalg.cholesky(r)[::-1, ::-1])), 'f')
    return w, m, u


def settle(w, u, c, price=1, least=1, most=6, joint=1, threads=1):
    v, q, kind = w.copy(), np.empty(w.shape, '<i2'), np.empty((K // 4, N // 32), 'u1')
    c = np.ascontiguousarray(c, 'f')
    library().zd_settle(address(v), K, N, address(u), address(c), price, least, most, joint, threads, address(q),
                        address(kind))
    return q, kind


class Rounding(unittest.TestCase):
    def test_factor(self):
        """The inverse of the covariance is UᵀU: the test's own part must be right."""
        _, m, u = problem(1)
        self.assertLess(np.abs(u.T.astype('d') @ u @ m - np.eye(K)).max(), 1e-3)

    def test_numbers(self):
        w, _, u = problem(2)
        size = np.sqrt((w**2).mean(0))
        for joint in 0, 1:
            for least, most in (1, 6), (2, 3), (4, 8):
                with self.subTest(joint=joint, bits=(least, most)):
                    q, kind = settle(w, u, size * .15, 1, least, most, joint)
                    bits, t = kind & 15, 2 + (kind >> 4)
                    self.assertTrue(((bits >= least) & (bits <= most) & (t <= 3)).all())
                    bits, t = (np.repeat(np.repeat(x.astype('i4'), 4, 0), 32, 1) for x in (bits, t))
                    y = (q // t - 1) // 2
                    np.testing.assert_array_equal(t * (2 * y + 1), q)
                    self.assertTrue(((y >= -(1 << bits - 1)) & (y < 1 << bits - 1)).all())
                    if not joint:  # the parity rule, in the order in which the columns are visited
                        o = y.reshape(K, -1, 32)[:, :, [4 * (i % 8) + i // 8 for i in range(32)]] & 3
                        low, high = o & 1, o >> 1
                        rule = np.roll(low, 1, 2) ^ np.roll(low, -2, 2) ^ np.roll(low, -3, 2)
                        np.testing.assert_array_equal(high, rule)

    def test_error_and_size(self):
        """More bits, less error; and the errors of one input are made up for by the others."""
        w, m, u = problem(3)
        size = np.sqrt((w**2).mean(0))

        def error(v):
            d = (v - w).astype('d')
            return np.sqrt((d * (m @ d)).sum() / (w * (m @ w)).sum())

        for joint in 0, 1:
            errors, sizes = [], []
            for fine in .4, .2, .1:
                q, kind = settle(w, u, size * fine, joint=joint, most=8)
                errors.append(error(q * (size * fine)))
                sizes.append(((kind & 15) - (1 - joint)).mean())
            with self.subTest(joint=joint):
                self.assertTrue(errors[0] > errors[1] > errors[2] and sizes[0] < sizes[1] < sizes[2], (errors, sizes))
                step = size * (.2 if joint else .4)  # half the distance of numbers without a rule, as many per bit
                plain = step * (2 * np.floor(w / (2 * step)) + 1)
                self.assertLess(errors[2], .8 * error(plain))

    def test_price(self):
        w, _, u = problem(4)
        c = np.sqrt((w**2).mean(0)) * .15
        sizes = [(settle(w, u, c, price)[1] & 15).mean() for price in (.2, 1, 5)]
        self.assertTrue(sizes[0] > sizes[1] > sizes[2], sizes)

    def test_threads(self):
        w, _, u = problem(5)
        c = np.sqrt((w**2).mean(0)) * .15
        for joint in 0, 1:
            one, three = (settle(w, u, c, joint=joint, threads=n) for n in (1, 3))
            for a, b in zip(one, three):
                np.testing.assert_array_equal(a, b)

    def test_packed(self):
        """Every kind of block comes back. The library reads what it has written and gives an error if it differs."""
        rng = np.random.default_rng(6)
        for joint in False, True:
            kinds = [(b, 2) for b in range(1 if joint else 2, 9)] + [(b, 3) for b in range(1 if joint else 2, 8)]
            kind = rng.integers(0, len(kinds), (K // 4, N // 32))
            bits, t = np.array(kinds, 'i4')[kind].transpose(2, 0, 1)
            b, s = (np.repeat(np.repeat(x, 4, 0), 32, 1) for x in (bits, t))
            y = (rng.random((K, N)) * (1 << b)).astype('i4') - (1 << b - 1)
            if not joint:  # bit 1 is what the parities say
                o = y.reshape(K, -1, 32)
                order = np.array([4 * (i % 8) + i // 8 for i in range(32)])
                low = o[:, :, order] & 1
                rule = np.roll(low, 1, 2) ^ np.roll(low, -2, 2) ^ np.roll(low, -3, 2)
                o[:, :, order] = (o[:, :, order] & ~2) | rule << 1
                y = np.where(b == 2, (y + 2 & 3) - 2, y)  # there it is the sign
            w = (s * (2 * y + 1)).astype('<i2')
            code = (bits + 16 * (t - 2)).astype('u1')
            data, at = blocks(w, code, np.zeros((N // 32, 0), 'u1'), joint=joint)
            self.assertEqual(len(at), N // 32)
            least = 16 * (bits - (not joint)).sum()
            self.assertTrue(least < len(data) < least + 200 * N // 32, (joint, least, len(data)))
            w[0, 0] += 1  # no number of a grid
            with self.assertRaises(Exception):
                blocks(w, code, np.zeros((N // 32, 0), 'u1'), joint=joint)

    def test_largest(self):
        """Nothing is lost if all blocks have the most bits."""
        for k, n in (2048, 160), (1028, 32), (4, 32):
            data, at = blocks(np.full((k, n), 2, 'i2'), np.full((k // 4, n // 32), 13, 'u1'), np.zeros((n // 32, 128), 'u1'))
            sections = [min(k - a, 1024) // 4 for a in range(0, k, 1024)]
            size = 128 + sum(32 + (s + 15) // 16 * 16 + s * 192 for s in sections)
            self.assertEqual(len(data), n // 32 * size)
            np.testing.assert_array_equal(at, (np.arange(n // 32) * size + 128) // 16)


if __name__ == '__main__':
    unittest.main()
