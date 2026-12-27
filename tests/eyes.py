"""Small random eyes of hybrid models, and an independent evaluation of them in NumPy."""
import math

import numpy as np

from hybrids import HybridReference
from synthetic import grid
from zerodram.large import write_eye


def eye(path, model, seed=0, out=128, dim=96, heads=4, layers=2, hidden=128, patch=8, side=2, table=5, least=4, most=64, token=(5, 6, 7), wide=.02,
        times=1):
    """Writes a random eye for the model in this file, whose vectors have `out` numbers, and returns it. times: how large they are."""
    rng = np.random.default_rng(seed)
    noise = lambda *s: rng.normal(size=s).astype('f')
    unit = dim // heads
    some = next(k for k in range(1, heads + 1) if k * unit % 32 == 0 and heads % k == 0)

    def matrix(k, n, size, row=None):
        w, kind = grid(rng, k, n, wide=wide)
        scale = np.exp(.3 * noise(k))
        length = np.sqrt(((w * scale[:, None].astype('d'))**2).sum(0) + 1)
        to = np.concatenate([rng.permutation(row or n) for _ in range(n // (row or n))])
        return w, kind, scale, (size * np.exp(.3 * noise(n)) / length).astype('f'), .1 * noise(n), to

    pair = lambda: (np.exp(.2 * noise(dim)), .1 * noise(dim))
    four = dim * side * side
    e = dict(heads=heads, some=some, patch=patch, side=side, table=table, least=least, most=most, token=token, eps=1e-6, base=1e3, mean=(.5, .4, .3),
             range=(.5, .25, .2), start=matrix(3 * patch * patch, dim, 1), places=(.3 * noise(table * table, dim)).astype('f2'),
             layers=[((*pair(), matrix(dim, 3 * dim, 1, 3 * some * unit), matrix(dim, dim, .5)), (*pair(), matrix(dim, hidden, 1), matrix(hidden, dim, .5)))
                     for _ in range(layers)], end=(*pair(), matrix(four, 192, 1), matrix(192, out, times)))
    write_eye(path, e, model)
    return e


def shares(old, new):
    """[new, old]: a row or column of a picture with another size is a sum of old ones. Cubic, and wider when it gets smaller."""
    step = old / new
    wide = max(step, 1)
    out = np.zeros((new, old))
    for i in range(new):
        at = (i + .5) * step
        some = np.arange(max(int(at - 2 * wide + .5), 0), min(int(at + 2 * wide + .5), old))
        x = np.abs((some + .5 - at) / wide)
        y = np.where(x < 1, 1.5 * x**3 - 2.5 * x**2 + 1, np.where(x < 2, -.5 * x**3 + 2.5 * x**2 - 4 * x + 2, 0))
        out[i, some] = y / y.sum()
    return out


def fitted(rgb, height, width):
    """The picture with this size, in bytes."""
    byte = lambda x: np.clip(np.rint(x), 0, 255)
    x = rgb.astype('d')
    if x.shape[1] != width:
        x = byte(np.tensordot(x, shares(x.shape[1], width), (1, 1)).transpose(0, 2, 1))
    if x.shape[0] != height:
        x = byte(np.tensordot(shares(x.shape[0], height), x, (1, 0)))
    return x


def product(x, matrix):
    w, _, scale, columns, bias, to = matrix
    y = x * scale.astype('d') @ w * columns.astype('d') + bias
    return y, to


class EyeReference:
    """The eye with exact products in FP64."""

    def __init__(self, e):
        self.e = e

    def placed(self, x, matrix):
        y, to = product(x, matrix)
        out = np.empty_like(y)
        out[:, to] = y
        return out

    def normal(self, x, by, plus):
        x = x - x.mean(1, keepdims=True)
        return x / np.sqrt((x * x).mean(1, keepdims=True) + self.e['eps']) * by.astype('d') + plus

    def see(self, rgb, rows, columns):
        """The vectors [rows * columns, out]."""
        e = self.e
        P, side, T, H = e['patch'], e['side'], e['table'], e['heads']
        x = (fitted(rgb, rows * side * P, columns * side * P) / 255 - e['mean']) / e['range']
        rows, columns = rows * side, columns * side
        # the squares of a vector follow each other
        place = np.array([(r + i, c + j) for r in range(0, rows, side) for c in range(0, columns, side) for i in range(side) for j in range(side)])
        x = np.array([x[r * P:r * P + P, c * P:c * P + P].transpose(2, 0, 1).ravel() for r, c in place])
        x = self.placed(x, e['start'])
        D = x.shape[1]
        learned = e['places'].astype('d').reshape(T, T, D)
        for k, (r, c) in enumerate(place):
            r, c = (i * (T - 1) / (n - 1) if n > 1 else 0 for i, n in ((r, rows), (c, columns)))
            i, j = int(r), int(c)
            a, b = min(i + 1, T - 1), min(j + 1, T - 1)
            x[k] += (1 - r + i) * ((1 - c + j) * learned[i, j] + (c - j) * learned[i, b]) + (r - i) * ((1 - c + j) * learned[a, j] + (c - j) * learned[a, b])
        unit = D // H
        speed = e['base']**(-np.arange(unit // 4) / (unit // 4))
        angle = np.concatenate([place[:, :1] * speed, place[:, 1:] * speed], 1)[:, None]  # half of the angles for rows, half for columns
        cos, sin = np.cos(angle), np.sin(angle)

        def turn(v):
            a, b = v[..., :unit // 2], v[..., unit // 2:]
            return np.concatenate([a * cos - b * sin, b * cos + a * sin], -1)

        for (by, plus, ask, tell), (by2, plus2, up, down) in e['layers']:
            y, to = product(self.normal(x, by, plus), ask)
            S, told = e['some'] * unit, np.empty((len(x), H, unit))
            for first in range(0, H, e['some']):
                part = np.empty((len(x), 3 * S))
                some = slice(3 * first * unit, 3 * first * unit + 3 * S)
                part[:, to[some]] = y[:, some]
                q, k, v = part.reshape(len(x), 3, e['some'], unit).transpose(1, 0, 2, 3)
                score = np.einsum('qhu,khu->hqk', turn(q), turn(k)) / math.sqrt(unit)
                share = np.exp(score - score.max(2, keepdims=True))
                told[:, first:first + e['some']] = np.einsum('hqk,khu->qhu', share / share.sum(2, keepdims=True), v)
            x = x + self.placed(told.reshape(len(x), D), tell)
            y = self.placed(self.normal(x, by2, plus2), up)
            y = .5 * y * (1 + np.tanh(math.sqrt(2 / math.pi) * (y + .044715 * y**3)))
            x = x + self.placed(y, down)
        by, plus, up, down = e['end']
        y = self.placed(self.normal(x, by, plus).reshape(-1, D * side * side), up)
        return self.placed(y * .5 * (1 + np.vectorize(math.erf)(y / math.sqrt(2))), down)


class SeeingReference(HybridReference):
    """The model with pictures among the tokens. These have numbers below zero, and `given` has their places: that of the first token,
    rows, columns and vectors. blank: the token that stands for each of them where only a token will do."""

    def __init__(self, m, given, blank):
        super().__init__(m, 1)
        self.given, self.blank = given, blank

    def start(self, ids, t):
        for at, rows, columns, vectors in self.given:
            if at <= t < at + rows * columns:
                return np.tile(vectors[t - at].astype('d'), (len(super().start([0], 0)), 1))
        return super().start(ids, t)

    def run(self, ids):
        place, now, t, first = [], 0, 0, {at: (rows, columns) for at, rows, columns, _ in self.given}
        while t < len(ids):
            if t in first:  # all at the same time, each in its row and column. Then it goes on after the longer side
                rows, columns = first[t]
                place += [(now, now + r, now + c) for r in range(rows) for c in range(columns)]
                now, t = now + max(rows, columns), t + rows * columns
            else:
                place.append((now,) * 3)
                now, t = now + 1, t + 1
        axis = [1 if j % 3 == 1 else 2 if j % 3 == 2 and j < 30 else 0 for j in range(32)]
        angle = np.array(place)[:, axis] * self.m['speed']
        self.cos, self.sin = np.cos(angle).astype('f').astype('d'), np.sin(angle).astype('f').astype('d')
        return super().run(np.where(np.asarray(ids) < 0, self.blank, ids))


def needed(e, rgb, most=0):
    """Rows and columns of the vectors for a picture, and whether it has details that are lost: the least of some sizes that keeps what
    can be seen."""
    unit, (h, w) = e['patch'] * e['side'], rgb.shape[:2]
    light, most = np.array([.299, .587, .114]), min(most or e['most'], e['most'])

    def size(n):
        r, c = max(1, round(h / unit)), max(1, round(w / unit))
        if r * c > n:
            by = math.sqrt(h * w / n) / unit
            r = min(n, max(1, int(h / by / unit)))
            c = min(n // r, max(1, int(w / by / unit)))
        elif r * c < e['least']:
            by = math.sqrt(e['least'] / (h * w)) * unit
            r, c = math.ceil(h * by / unit), math.ceil(w * by / unit)
        return r, c

    for n in 256, 400, 576, 784, most:
        r, c = size(min(n, most))
        if r * c * unit * unit > .95 * h * w or h < 32 or w < 32:
            return r, c, False
        back = fitted(fitted(rgb, r * unit, c * unit), h, w)
        cut = lambda x: (x @ light)[:h // 32 * 32, :w // 32 * 32].reshape(h // 32, 32, w // 32, 32).transpose(0, 2, 1, 3).reshape(-1, 1024)
        old, gone = cut(rgb.astype('d')), (cut(rgb.astype('d') - back)**2).mean(1)
        share = np.where(gone > 200, gone / (old.var(1) + 50), 0)
        if n >= most or (share > .3).mean() < .003:
            return r, c, bool((share > .4).mean() > .01)
