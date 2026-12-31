"""Makes the file with which the engine finds the likely next words of a model without a look at all of its token table.

    sieve.py MODEL.zdram OUT.sieve TEXTS... [--ahead MODEL.scout] [--engine]    TEXTS: files with text, or with numbers of tokens (.i32, 32 bits each)

The score of a word is the product of the state of the model and the row of the word in the token table. This file has a rough copy of
the rows, in two parts of 192 bytes a word. The engine reads the first part for all words, the second one for those that can still be
among the best, and the table only for the few that are left. docs/selection.md has the details, and src/sieve.hpp the layout of the file.

A copy is good if it is exact where the states are large, so the texts should be like those that the model will write: its own answers.
10,000 words of them are enough. The last fifth of the states is not used for the file. It shows at the end what the file is worth.

If a network guesses several words at once for the model (--ahead), a third of the states are its own. They are large in other places: a file for
Muse Glimmer 1.5 that was made without them finds the best word of the network in 2 to 10 of 100 places, and one with them in 96 to 100.

Needs numpy, the library of the engine, room for the token table in single precision (2.9 GB for Qwen4), and two minutes. With --engine the engine
makes the file, as it does for models that come without one: in seconds, and with little memory."""
import argparse
import ctypes
import hashlib
import struct
import sys
import time
from pathlib import Path

import numpy as np

import zerodram as zd

SIZES, LINES, R, HEAD, PIECE = (1, 2, 4, 8, 16), 16, 32, 4096, 1 << 20
np.seterr(all='ignore')  # Accelerate reports errors in products that have none
started = time.time()


def log(*a):
    print(f'{time.time() - started:4.0f} s ', *a, flush=True)


def table(m, step=64):
    """The rows of the token table as the engine sees them [vocab, dim]."""
    W, small = np.empty((m.vocab, m.dim), 'f'), 2.**-8  # some models have a limit for the scores, which small ones do not feel
    for i in range(0, m.dim, step):
        W[:, i:i + step] = m.scores(np.eye(m.dim, dtype='f')[i:i + step] * small).T / small
    return W


def states(m, files, most, places=0):
    """The states of the model for some texts. places: after every 16 words also those of the network beside it, for so many words that may follow."""
    out, n, step = [], 0, 16 if places else 256
    for f in map(Path, files):
        ids = np.fromfile(f, '<i4') if f.suffix == '.i32' else m.encode(f.read_text('utf8', 'replace'))
        for i in range(0, len(ids), 4096):
            with m.session(4096) as s:
                for j in range(i, min(i + 4096, len(ids)), step):
                    out.append(zd.run([(s, ids[j:min(j + step, i + 4096)].tolist())])[0])
                    if places and j + step < min(i + 4096, len(ids)):
                        out.append(s.ahead(ids[j + step], places))
                        n += places
                    n += min(step, i + 4096 - j, len(ids) - j)
            if n >= most:
                return np.concatenate(out)[:most]
    return np.concatenate(out)


def nearest(x, c):
    """The nearest of 16 centres c [groups, 16, size] for x [groups, rows, size]."""
    out, half = np.empty(x.shape[:2], 'u1'), .5 * (c * c).sum(2)
    for i in range(0, x.shape[1], 16384):
        out[:, i:i + 16384] = (np.matmul(x[:, i:i + 16384], c.transpose(0, 2, 1)) - half[:, None]).argmax(2)
    return out


def centres(x, rng, rounds=8):
    """16 centres for every group of x [groups, rows, size]."""
    groups, n, size = x.shape
    if size > 1:
        c = x[:, rng.permutation(n)[:16]].copy()
    else:
        c = np.quantile(x[:, :, 0], (np.arange(16) + .5) / 16, 1).T[:, :, None].astype('f')
    for _ in range(rounds):
        a = nearest(x, c)
        for g in range(groups):
            count = np.bincount(a[g], minlength=16)
            for d in range(size):
                c[g, :, d] = np.where(count, np.bincount(a[g], x[g, :, d], 16) / np.maximum(count, 1), c[g, :, d])
    return c


def plan(energy, codes):
    """Which numbers of a row share a code: the more they matter, the fewer. Returns their order, and how many groups of every size
    there are."""
    order = np.argsort(-energy, kind='stable')
    e = np.maximum(energy[order], 1e-30)

    def groups(level):
        bits, out, more = .5 * np.log2(e / level), [], 0
        edges = np.inf, 2.2, 1.2, .6, .25, -np.inf
        for size, high, low in zip(SIZES, edges, edges[1:]):
            more += int(((bits >= low) & (bits < high)).sum())
            out.append(more // size)
            more %= size
        return out

    low, high = float(e[-1]) * 1e-9, float(e[0]) * 1e9
    for _ in range(100):
        middle = (low * high)**.5
        low, high = (middle, high) if sum(groups(middle)) > codes else (low, middle)
    return order, groups(high)


def code(W, codes, sample, rng):
    """Takes the best rough copy with so many codes out of W, in place. Returns the order of the numbers, the sizes of the groups, their
    centres one after the other, the codes [vocab, groups], and the products of the copy with W."""
    energy = sum((W[i:i + 16384]**2).sum(0, 'd') for i in range(0, len(W), 16384)) / len(W)
    order, sizes = plan(energy, codes)
    if sum(sizes) % 2:  # two codes share a byte
        i = next(i for i in range(4) if sizes[i] > 1)
        sizes[i] -= 2
        sizes[i + 1] += 1
    at, all_codes, all_centres, dot = 0, [], [], np.zeros(len(W), 'f')
    for size, n in zip(SIZES, sizes):
        for i in range(0, n, 32):
            own = order[at + i * size:at + min(n, i + 32) * size]
            x = W[:, own].reshape(len(W), -1, size).transpose(1, 0, 2)
            c = centres(x[:, sample], rng)
            a = nearest(x, c)
            copy = np.stack([c[g][a[g]] for g in range(len(c))], 1).reshape(len(W), -1)
            dot += (copy * W[:, own]).sum(1)
            W[:, own] -= copy
            all_codes.append(a)
            all_centres.append(c.transpose(0, 2, 1).ravel())  # [numbers of the group][16]
        at += n * size
    return order, sizes, np.concatenate(all_centres), np.concatenate(all_codes).T, dot


def squares(W):
    return np.concatenate([(W[i:i + 16384]**2).sum(1) for i in range(0, len(W), 16384)])


def build(W, H, scan=192, second=192, common=50000, seed=0):
    """The parts of the file from the table W, which is lost, and from states H. scan, second: bytes for a word in both parts."""
    V, D = W.shape
    rng = np.random.default_rng(seed)
    if len(H) > 16000:
        H = H[np.sort(rng.permutation(len(H))[:16000])]
    W -= W.mean(0)  # this changes all scores by the same
    spread = np.sqrt((W * W).mean(0)) + 1e-9
    # A few directions that have most of the score get a byte each. The rest is divided by its usual size.
    X = H[:8000] * spread
    P = np.linalg.eigh((X.T @ X).astype('d'))[1][:, ::-1][:, :LINES].T.astype('f')
    lines = np.concatenate([(w / spread) @ P.T for w in np.array_split(W, 32)])
    step = np.abs(lines).max(0) / 127 + 1e-9
    lines = np.round(lines / step).astype('i1')
    aim, back = P * spread * step[:, None], P / spread / step[:, None]
    H = H - (H @ aim.T) @ back
    usual = np.sqrt((H * H).mean(0) + 1e-3 * (H * H).mean())
    W *= usual
    size = np.sqrt(squares(W)) + 1e-9
    W /= size[:, None]  # so words with large rows are as exact as the others
    share = np.where(np.arange(V) < common, .5 / min(common, V), .5 / max(V - common, 1))
    sample = np.sort(rng.choice(V, min(V, 16384), False, share / share.sum()))
    out = dict(lines=lines, aim=aim, back=back, fit=1 / usual, looks=[])
    dot, least = np.zeros(V, 'f'), (.15, .3)
    before = np.ones(V, 'f')
    for bytes_, low in zip((scan - LINES, second), least):
        order, sizes, c, a, d = code(W, 2 * bytes_, sample, rng)
        dot += d
        left = squares(W)
        # The copy is too short. This makes up for it, and what is missing then says how wrong a score can be.
        k = 1 / np.maximum(dot, low)
        miss = np.sqrt(np.maximum(1 - 2 * k * dot + k * k * np.maximum(2 * dot - 1 + left, 0), 0))
        out['looks'].append(dict(order=order, sizes=sizes, centres=c, codes=a, scale=k * size, miss=miss * size / D**.5))
        log(f'{bytes_} bytes a word, groups of {SIZES}: {sizes}, {float(left.mean() / before.mean()):.3f} of the rows is missing')
    return out


def write(path, model, parts, allow=(1.5, 1), margin=(8, 8), most=(8192, 512), ahead=False):
    """The file for this model. allow: a score can be so much wrong, in units of how wrong it usually is. margin: after each look the words go on
    that can be up to so much below what one of them has for sure, but at most so many. ahead: some states were those of the network."""
    V, D = parts['lines'].shape[0], parts['aim'].shape[1]
    first, second = parts['looks']
    G = first['codes'].shape[1]
    # Panels of 32 words: the lines [LINES / 4][32 words][4], then the codes [groups][16 bytes], the last 16 words in the high bits.
    lines = parts['lines'].reshape(V // R, R, LINES // 4, 4).transpose(0, 2, 1, 3).reshape(V // R, -1).view('u1')
    codes = first['codes'].reshape(V // R, R, G)
    codes = (codes[:, :16] | codes[:, 16:] << 4).transpose(0, 2, 1).reshape(V // R, -1)
    data = [parts['aim'].astype('<f4'), parts['back'].astype('<f4'), parts['fit'].astype('<f4')]
    data += [x['order'].astype('<u2') for x in (first, second)] + [x['centres'].astype('<f4') for x in (first, second)]
    data += [x['scale'].astype('<f2') for x in (first, second)] + [x['miss'].astype('<f2') for x in (first, second)]
    data += [np.concatenate((lines, codes), 1), second['codes'][:, ::2] | second['codes'][:, 1::2] << 4]
    places, at = [], HEAD
    for i, x in enumerate(data):
        at = -(-at // (16384 if i == len(data) - 2 else 64)) * (16384 if i == len(data) - 2 else 64)
        places.append(at)
        at += x.nbytes
    image = np.zeros(at, 'u1')
    for place, x in zip(places, data):
        image[place:place + x.nbytes] = np.ascontiguousarray(x).view('u1').ravel()
    with open(model, 'rb') as f:
        f.seek(216)
        digest = f.read(32)
    check = zd.core.library().zd_checksum
    check.argtypes, check.restype = (ctypes.c_void_p, ctypes.c_int64), ctypes.c_uint32
    sums = [check(image[i:].ctypes.data, min(PIECE, at - i)) for i in range(HEAD, at, PIECE)]

    def head(own):
        h = struct.pack('<8sq5i10i4fi13q', b'ZDSIEVE1', at, D, V, LINES, *most, *first['sizes'], *second['sizes'], *allow, *margin, 1, *places)
        return (h + digest + own + struct.pack('<2i', ahead, 0)).ljust(512, b'\0') + struct.pack(f'<{len(sums)}I', *sums).ljust(HEAD - 512, b'\0')

    if len(sums) > (HEAD - 512) // 4:
        raise ValueError('the table is too large')
    image[:HEAD] = np.frombuffer(head(hashlib.sha256(head(bytes(32))).digest()), 'u1')
    image.tofile(path)


def test(m, H, path, k=40, heat=.6, share=.95):
    """What the file loses against a look at the whole table: how many states miss a word that could be drawn at this temperature, among
    those that have this share of the chance, and how likely these words are."""
    looks = []
    for file in None, path:
        if file:
            m.sieve(file)
        looks.append([np.concatenate(x) for x in zip(*(m.select(H[i:i + 4], k, False) for i in range(0, len(H), 4)))])
    (want, score), (got, found) = looks
    same = want[:, :, None] == got[:, None]
    if (np.where(same, score[:, :, None] - found[:, None], 0) != 0).any():
        raise ValueError('some scores are wrong')
    chance = np.exp((score - score[:, :1]) / heat)
    drawn = np.cumsum(chance, 1) - chance < share * chance.sum(1, keepdims=True)
    lost = np.where(drawn & ~same.any(2), chance, 0).sum(1) / np.where(drawn, chance, 0).sum(1)
    return (lost > 0).mean(), lost.mean()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('model')
    p.add_argument('out')
    p.add_argument('texts', nargs='+')
    p.add_argument('--states', type=int, default=40000, help='as many of them at most')
    p.add_argument('--ahead', help='the file of the network that guesses several words, for a model that has one')
    p.add_argument('--engine', action='store_true', help='the engine makes it')
    p.add_argument('--memory', type=float, default=0, help='limit for the engine, in GB')
    a = p.parse_args()
    if not a.out.endswith('.sieve'):
        sys.exit('the file should be called NAME.sieve, and lie beside NAME.zdram')
    m = zd.Model(a.model, memory=int(a.memory * 1e9))
    if a.ahead:
        m.flare(a.ahead)
    H = states(m, a.texts, a.states, m.places - 1 if a.ahead else 0)
    log(f'{len(H)} states of {m.dim} numbers')
    use = len(H) * 4 // 5
    if a.engine:
        m.sift(a.out, H[:use])
    else:
        write(a.out, a.model, build(table(m), H[:use]), ahead=bool(a.ahead))
    log(f'{Path(a.out).stat().st_size / 1e6:.0f} MB')
    if len(H) > use:
        log('{} other states: {:.3%} miss a word that could be drawn, with a chance of {:.2e} on average'.format(len(H) - use, *test(m, H[use:], a.out)))
