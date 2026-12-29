"""Small GGUF files with random weights, and what comes out of them, calculated slowly and exactly. Every pattern of bits is a weight in these files, so
the blocks are random bytes, and the numbers here come from the description of the format alone."""
import struct

import numpy as np

F32, F16, Q4_0, Q4_1, Q5_0, Q5_1, Q8_0, Q2_K, Q3_K, Q4_K, Q5_K, Q6_K, IQ4_NL, IQ4_XS, BF16, MXFP4 = 0, 1, 2, 3, 6, 7, 8, 10, 11, 12, 13, 14, 20, 23, 30, 39
NAMES = {F32: 'F32', F16: 'F16', Q4_0: 'Q4_0', Q4_1: 'Q4_1', Q5_0: 'Q5_0', Q5_1: 'Q5_1', Q8_0: 'Q8_0', Q2_K: 'Q2_K', Q3_K: 'Q3_K', Q4_K: 'Q4_K',
         Q5_K: 'Q5_K', Q6_K: 'Q6_K', IQ4_NL: 'IQ4_NL', IQ4_XS: 'IQ4_XS', BF16: 'BF16', MXFP4: 'MXFP4'}
SIZE = {F32: (1, 4), F16: (1, 2), BF16: (1, 2), Q4_0: (32, 18), Q4_1: (32, 20), Q5_0: (32, 22), Q5_1: (32, 24), Q8_0: (32, 34), Q2_K: (256, 84),
        Q3_K: (256, 110), Q4_K: (256, 144), Q5_K: (256, 176), Q6_K: (256, 210), IQ4_NL: (32, 18), IQ4_XS: (256, 136), MXFP4: (32, 17)}
BLOCKS = [t for t in SIZE if t not in (F32, F16, BF16)]
UNEVEN = np.array([-127, -104, -83, -65, -49, -35, -22, -10, 1, 13, 25, 38, 53, 69, 89, 113])
FOURS = np.array([0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12])


def half(b):
    """Half precision numbers of two bytes each [n, 2]."""
    return np.ascontiguousarray(b).view('<f2').astype('d')


def nibbles(b):
    """Low halves of all bytes, then the high ones."""
    return np.concatenate([b & 15, b >> 4], 1).astype('i8')


def bits(b):
    """[n, bytes] -> [n, 8 bytes], the lowest bit first."""
    return np.unpackbits(b, axis=1, bitorder='little').astype('i8')


def weights(kind, data):
    """The weights of some blocks, in the order of the file. data: bytes."""
    count, size = SIZE[kind]
    b = np.frombuffer(data, 'u1').reshape(-1, size)
    n = len(b)
    if kind == F32:
        w = b.copy().view('<f4').astype('d')
    elif kind == F16:
        w = half(b)
    elif kind == BF16:
        w = np.concatenate([np.zeros((n, 2), 'u1'), b], 1).view('<f4').astype('d')
    elif kind == Q8_0:
        w = half(b[:, :2]) * b[:, 2:].copy().view('i1')
    elif kind == Q4_0:
        w = half(b[:, :2]) * (nibbles(b[:, 2:]) - 8)
    elif kind == Q4_1:
        w = half(b[:, :2]) * nibbles(b[:, 4:]) + half(b[:, 2:4])
    elif kind == Q5_0:
        w = half(b[:, :2]) * (nibbles(b[:, 6:]) + 16 * bits(b[:, 2:6]) - 16)
    elif kind == Q5_1:
        w = half(b[:, :2]) * (nibbles(b[:, 8:]) + 16 * bits(b[:, 4:8])) + half(b[:, 2:4])
    elif kind == MXFP4:
        w = 2.**(b[:, :1].astype('i8') - 128) * FOURS[nibbles(b[:, 1:])]
    elif kind == IQ4_NL:
        w = half(b[:, :2]) * UNEVEN[nibbles(b[:, 2:])]
    elif kind == IQ4_XS:
        top = b[:, 2].astype('i8') | b[:, 3].astype('i8') << 8
        factor = np.stack([(b[:, 4 + j // 2].astype('i8') >> 4 * (j % 2) & 15 | (top >> 2 * j & 3) << 4) - 32 for j in range(8)], 1)
        q = np.concatenate([UNEVEN[nibbles(b[:, 8 + 16 * j:24 + 16 * j])] for j in range(8)], 1)
        w = half(b[:, :2]) * np.repeat(factor, 32, 1) * q
    elif kind in (Q4_K, Q5_K):
        s = b[:, 4:16].astype('i8')
        scale = np.concatenate([s[:, :4] & 63, s[:, 8:] & 15 | s[:, :4] >> 6 << 4], 1)
        less = np.concatenate([s[:, 4:8] & 63, s[:, 8:] >> 4 | s[:, 4:8] >> 6 << 4], 1)
        q = b[:, 16 if kind == Q4_K else 48:]
        q = np.concatenate([nibbles(q[:, 32 * j:32 * j + 32]) for j in range(4)], 1)
        if kind == Q5_K:
            q = q + 16 * bits(b[:, 16:48]).reshape(n, 32, 8).transpose(0, 2, 1).reshape(n, 256)
        w = half(b[:, :2]) * np.repeat(scale, 32, 1) * q - half(b[:, 2:4]) * np.repeat(less, 32, 1)
    elif kind == Q6_K:
        q = np.concatenate([nibbles(b[:, 64 * j:64 * j + 64]) for j in range(2)], 1)
        t = b[:, 128:192].astype('i8')
        t = np.concatenate([t[:, 32 * h:32 * h + 32] >> 2 * i & 3 for h in range(2) for i in range(4)], 1)
        w = half(b[:, 208:]) * np.repeat(b[:, 192:208].copy().view('i1').astype('i8'), 16, 1) * (q + 16 * t - 32)
    elif kind == Q3_K:
        high = bits(b[:, :32]).reshape(n, 32, 8).transpose(0, 2, 1).reshape(n, 256)
        t = b[:, 32:96].astype('i8')
        t = np.concatenate([t[:, 32 * h:32 * h + 32] >> 2 * i & 3 for h in range(2) for i in range(4)], 1)
        s = b[:, 96:108].astype('i8')
        factor = np.concatenate([s[:, :8] & 15, s[:, :8] >> 4], 1) | np.concatenate([s[:, 8:] >> 2 * i & 3 for i in range(4)], 1) << 4
        w = half(b[:, 108:]) * np.repeat(factor - 32, 16, 1) * (t + 4 * high - 4)
    elif kind == Q2_K:
        t = b[:, 16:80].astype('i8')
        t = np.concatenate([t[:, 32 * h:32 * h + 32] >> 2 * i & 3 for h in range(2) for i in range(4)], 1)
        w = half(b[:, 80:82]) * np.repeat(b[:, :16].astype('i8') & 15, 16, 1) * t - half(b[:, 82:]) * np.repeat(b[:, :16].astype('i8') >> 4, 16, 1)
    return w.reshape(n, count)


def noise(rng, kind, n, size=1.):
    """n random blocks, with factors that make weights of about this size."""
    count, room = SIZE[kind]
    if kind == F32:
        return rng.normal(0, size, n).astype('<f4').tobytes()
    if kind == F16:
        return rng.normal(0, size, n).astype('<f2').tobytes()
    if kind == BF16:
        return rng.normal(0, size, n).astype('<f4').view('<u2')[1::2].tobytes()
    b = rng.integers(0, 256, (n, room), 'u1')

    def put(at, largest, sign=False):
        x = rng.uniform(.3, 1, n) * size * 2 / largest
        b[:, at:at + 2] = (x * rng.choice([-1, 1], n) if sign else x).astype('<f2')[:, None].view('u1')
    if kind in (Q4_0, IQ4_NL):
        put(0, 8 if kind == Q4_0 else 127)
    elif kind in (Q4_1, Q5_1):
        put(0, 15 if kind == Q4_1 else 31), put(2, 1, True)
    elif kind == Q5_0:
        put(0, 16)
    elif kind == Q8_0:
        put(0, 128)
    elif kind == IQ4_XS:
        put(0, 127 * 32)
    elif kind in (Q4_K, Q5_K):
        put(0, 63 * (15 if kind == Q4_K else 31)), put(2, 63 * 2)
    elif kind == Q6_K:
        put(208, 128 * 32)
    elif kind == Q3_K:
        put(108, 32 * 4)
    elif kind == Q2_K:
        put(80, 45), put(82, 30)
    else:
        b[:, 0] = np.clip(np.rint(rng.normal(np.log2(size) + 124.5, 1, n)), 1, 254)
    return b.tobytes()
