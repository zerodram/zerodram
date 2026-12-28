"""Makes the file of a fine-tuned Qwen4-35B-A3B that only holds what training has changed. It lies beside the file of the original model, from
which everything else comes (src/thin.hpp).

    python3 large/thin.py THIN.npz qwen4-35b.zdram swift-qwen4-35b.zdram [--rank 64]

THIN.npz: for every layer i the changes of its two attention matrices as products of thin ones, in the units and the order of the published model:
da-R-i [2048, R] and ua-R-i [R, outputs] for the queries, keys, values and gates, do-R-i and uo-R-i for the results, the directions that matter
most last, and with n{i} and norm{i} the weights of two of its norms. These tell how the dimensions of the file are ordered and which units its
inputs have: compress.py sorts the dimensions so that neighbours need the same bits, and scales the inputs of every matrix."""
import argparse
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'python'))
from zerodram.convert import HEADER  # noqa: E402
from zerodram.large import HYBRID_LAYER, HYBRID_MORE, MORE, write_thin  # noqa: E402

B, UNIT = 4, 128  # branches of the state; dimensions of a head


class Base:
    """The vectors of a file of kind 4"""

    def __init__(self, path):
        self.f = open(path, 'rb')
        top = self.f.read(4096)
        h, at = struct.unpack_from(HEADER, top), struct.calcsize(HEADER)
        assert h[2] == 4, 'this is not a hybrid model'
        self.layers, self.dim, self.kv, self.heads = h[4], h[5], h[7], h[8]
        head = struct.unpack_from('<' + MORE, top, at)[0]
        self.place, a, b, self.rank, keys, twins, *_ = struct.unpack_from(HYBRID_MORE[0], top, at + struct.calcsize(MORE))
        self.looks, self.outputs = a | b << 64, (keys * twins * UNIT, self.heads * head)  # of a recurrence and of an attention

    def half(self, at, n):
        self.f.seek(at)
        return np.frombuffer(self.f.read(2 * n), '<f2').astype('d')

    def layer(self, i):
        """Is it an attention; what the branches are multiplied with for the first matrix and what is subtracted; the same for the second one"""
        size = struct.calcsize(HYBRID_LAYER)
        self.f.seek(self.place + i * size)
        at, looks, four = struct.unpack(HYBRID_LAYER, self.f.read(size))[-1], self.looks >> i & 1, B * self.dim
        x = self.half(at, 6 * four + 2 * self.dim + 2 * self.outputs[looks])
        gate, rest = 3 * four + self.dim, x[6 * four + 2 * self.dim:]
        return bool(looks), x[2 * four:3 * four].reshape(B, -1), x[3 * four:gate], *np.split(rest, 2)


def order(base, norms):
    """The published place of every dimension of the file. The weights of the norms of the four branches have the same ratios in both"""
    ratio = lambda x: x / np.sqrt((x**2).sum(0)) * np.sign(x.sum(0))
    mine = np.concatenate([ratio(base.layer(i)[1]) for i in range(base.layers)]).T
    real = np.concatenate([ratio(n.reshape(B, -1).astype('d')) for n in norms]).T
    far = np.array([((x - real)**2).sum(1) for x in mine])
    place, near = far.argmin(1), np.sort(far, 1)
    assert len(set(place)) == len(place), 'the order of the dimensions is not clear'
    print(f'order of the dimensions: distance {np.sqrt(np.maximum(near[:, 0], 0).max()):.4f} at most, to the next ones {np.sqrt(near[:, 1].min()):.4f} at least')
    return place


def changes(base, d, rank):
    """For every layer the two changes as write_thin wants them, with only the last directions if there are more"""
    most = min(int(k.split('-')[1]) for k in d if k.startswith('da-') and int(k.split('-')[1]) >= rank)
    place = order(base, [d[f'n{i}'] for i in range(base.layers)])
    for i in range(base.layers):
        looks, w, s, ao, zo = base.layer(i)
        n = d[f'n{i}'].reshape(B, -1).astype('d')[:, place]
        unit = B * (w * n).sum(0) / (n * n).sum(0)  # of the inputs, from all four branches
        assert (np.abs(B * w - unit * n) < .01 * np.abs(unit * n).max(0)).all(), 'the units of the inputs are not clear'
        x = [d[f'{k}-{most}-{i}'].astype('d') for k in ('da', 'ua', 'do', 'uo')]
        x = [v[:, -rank:] if k % 2 == 0 else v[-rank:] for k, v in enumerate(x)]
        size = 1 if looks else np.resize(d[f'norm{i}'].astype('d').ravel(), len(ao))
        down, back = x[0][place] / unit[:, None], x[2] * (size / ao)[:, None]
        yield (down, padded(x[1]), s @ down), (back, x[3][:, place], zo @ back)


def padded(x):
    return np.pad(x, ((0, 0), (0, -x.shape[1] % 32)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('thin'), p.add_argument('base'), p.add_argument('out')
    p.add_argument('--rank', type=int, default=64)
    a = p.parse_args()
    write_thin(a.out, a.base, list(changes(Base(a.base), np.load(a.thin), a.rank)))
    print(f'{a.out}: {os.path.getsize(a.out) / 1e6:.1f} MB')
