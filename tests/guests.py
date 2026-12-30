"""Small GGUF files with random weights, and what comes out of them, calculated slowly and exactly. Every pattern of bits is a weight in these files, so
the blocks are random bytes, and the numbers here come from the description of the format alone."""
import struct

import numpy as np

from synthetic import BOUND, STEEP, softmax
from zerodram.large import speeds
from zerodram.text import characters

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


def numbers(kind):
    """Where a block has the numbers of its weights."""
    first = {Q4_0: 2, IQ4_NL: 2, Q4_1: 4, Q5_0: 2, Q5_1: 4, Q8_0: 2, MXFP4: 1, Q2_K: 16, Q3_K: 0, Q4_K: 16, Q5_K: 16, Q6_K: 0, IQ4_XS: 8}[kind]
    return slice(first, {Q2_K: 80, Q3_K: 96, Q6_K: 192}.get(kind, SIZE[kind][1]))


# ------------------------------------------------------------------------------------------------------------------------------------ files
LETTERS = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'f', 7: '?', 10: 'Q', 11: 'q', 12: 'd'}
TEXT, LIST = 8, 9


class File:
    """Reads such a file. at: {name: (kind, sizes with the numbers of a strip first, where it begins)}."""

    def __init__(self, path):
        self.data, self.p, self.item, self.meta, self.at = np.memmap(path, 'u1', 'r'), 4, None, {}, {}
        assert bytes(self.data[:4]) == b'GGUF' and self.number(4) == 3
        tensors, pairs = self.number(10), self.number(10)
        self.kinds = {}
        for _ in range(pairs):
            key = self.value(TEXT)
            kind = self.number(4)
            self.meta[key] = self.value(kind)
            self.kinds[key] = kind, self.item
        for _ in range(tensors):
            name = self.value(TEXT)
            sizes = tuple(self.number(10) for _ in range(self.number(4)))
            self.at[name] = self.number(4), sizes, self.number(10)
        edge = self.meta.get('general.alignment', 32)
        start = -(-self.p // edge) * edge
        self.at = {k: (kind, sizes, at + start) for k, (kind, sizes, at) in self.at.items()}

    def number(self, kind):
        size = struct.calcsize('<' + LETTERS[kind])
        self.p += size
        return struct.unpack('<' + LETTERS[kind], bytes(self.data[self.p - size:self.p]))[0]

    def value(self, kind):
        if kind == TEXT:
            n = self.number(10)
            self.p += n
            return bytes(self.data[self.p - n:self.p]).decode()
        if kind == LIST:
            self.item, n = self.number(4), self.number(10)
            return [self.value(self.item) for _ in range(n)]
        return self.number(kind)

    def __call__(self, name, part=None):
        """Weights [.., strips, numbers of a strip]. part: one of the first axis."""
        kind, sizes, at = self.at[name]
        count, size = SIZE[kind]
        shape = sizes[::-1] if part is None else sizes[-2::-1]
        n = int(np.prod(shape)) // count * size
        at += (part or 0) * n
        return weights(kind, bytes(self.data[at:at + n])).reshape(shape)


def pack(value, kind=None):
    """A value with its kind in front. Whole numbers are U32 if nothing else is said, others FP32."""
    if isinstance(value, tuple):
        kind, value = value
    if isinstance(value, str):
        value = value.encode()
    if isinstance(value, bytes):
        return struct.pack('<IQ', TEXT, len(value)) + value
    if isinstance(value, list):
        items = [pack(v) for v in value]
        return struct.pack('<IIQ', LIST, struct.unpack('<I', items[0][:4])[0] if items else TEXT, len(items)) + b''.join(v[4:] for v in items)
    if kind is None:
        kind = 7 if isinstance(value, bool) else 4 if isinstance(value, int) else 6
    return struct.pack('<I' + LETTERS[kind], kind, value)


def load(path):
    """What save() needs to write this file again."""
    f = File(path)
    meta = {k: [(f.kinds[k][1], x) for x in v] if f.kinds[k][0] == LIST else (f.kinds[k][0], v) for k, v in f.meta.items()}
    size = lambda kind, sizes: int(np.prod(sizes)) // SIZE[kind][0] * SIZE[kind][1]
    return meta, {k: (kind, sizes, bytes(f.data[at:at + size(kind, sizes)])) for k, (kind, sizes, at) in f.at.items()}


def save(path, meta, tensors, edge=32, version=3):
    """tensors: {name: (kind, sizes, bytes)}."""
    key = lambda s: struct.pack('<Q', len(s.encode())) + s.encode()
    head, body = b'GGUF' + struct.pack('<IQQ', version, len(tensors), len(meta)), b''
    head += b''.join(key(k) + pack(v) for k, v in meta.items())
    for name, (kind, sizes, data) in tensors.items():
        assert kind not in SIZE or len(data) == np.prod(sizes) // SIZE[kind][0] * SIZE[kind][1]
        head += key(name) + struct.pack(f'<I{len(sizes)}QIQ', len(sizes), *sizes, kind, len(body))
        body += data + bytes(-len(data) % edge)
    path.write_bytes(head + bytes(-len(head) % edge) + body)


# ----------------------------------------------------------------------------------------------------------------------------------- models
SPEECH = """the quick brown fox jumps over the lazy dog and then the other foxes run into the wood where they sleep until the morning comes
while the old man in the house reads a book about the sea and thinks of the time when he was young and the ship went out with the wind""".split()
OSS = '<|startoftext|>', '<|endoftext|>', '<|return|>', '<|constrain|>', '<|channel|>', '<|start|>', '<|end|>', '<|message|>', '<|call|>'
CHAT = '<|endoftext|>', '<|im_start|>', '<|im_end|>', '<think>', '</think>'
THINKS = "{%- for m in messages %}<|im_start|>{{ m.role }}\\n{{ m.content }}<|im_end|>\\n{%- endfor %}<|im_start|>assistant\\n{% if enable_thinking %}<think>{% endif %}"


def join(word, rank):
    """The parts of a word: always the pair with the smallest rank becomes one."""
    parts = list(word)
    while len(parts) > 1:
        best, i = min((rank.get((a, b), 1 << 30), i) for i, (a, b) in enumerate(zip(parts, parts[1:])))
        if best == 1 << 30:
            break
        parts[i:i + 2] = [parts[i] + parts[i + 1]]
    return parts


def words(vocab, names, plain=()):
    """The metadata of a small vocabulary, whose merges come from a short text. plain: names that belong to the text."""
    letters = characters()
    tokens, merges = list(letters), []
    texts = [[*(next(k for k, v in letters.items() if v == b) for b in (' ' + w).encode())] for w in SPEECH]
    while len(merges) < 120:
        count = {}
        for t in texts:
            for pair in zip(t, t[1:]):
                count[pair] = count.get(pair, 0) + 1
        a, b = max(count, key=lambda p: (count[p], p))
        merges.append((a, b))
        tokens.append(a + b)
        for t in texts:
            i = 0
            while i + 1 < len(t):
                if (t[i], t[i + 1]) == (a, b):
                    t[i:i + 2] = [a + b]
                i += 1
    kinds = [1] * len(tokens) + [4 if n in plain else 3 for n in names]
    tokens += names
    kinds += [5] * (vocab - len(tokens))
    tokens += [f'[PAD{i}]' for i in range(len(tokens), vocab)]
    return {'tokenizer.ggml.model': 'gpt2', 'tokenizer.ggml.tokens': tokens, 'tokenizer.ggml.token_type': [(5, k) for k in kinds],
            'tokenizer.ggml.merges': [a + ' ' + b for a, b in merges]}


def small(path, name='gpt-oss', seed=1, dense=Q8_0, inner=MXFP4, layers=3, dim=256, hidden=256, heads=4, kv=2, head=64, experts=32, top=4, vocab=448,
          window=24, positions=1000, two=True, plain=F32, router=F32, edge=32, split=0, more={}):
    """Writes a model with random weights. dense, inner: the blocks outside and inside of the experts, one kind or several that take turns. plain: the numbers
    of vectors."""
    rng, oss, mixed = np.random.default_rng(seed), name == 'gpt-oss', name != 'qwen3'

    def add(key, sizes, kinds, size=None):
        kind = kinds[len(tensors) % len(kinds)] if isinstance(kinds, tuple) else kinds
        n = int(np.prod(sizes)) // SIZE[kind][0]
        tensors[key] = kind, sizes, noise(rng, kind, n, size or 1.2 / sizes[0]**.5)

    def vector(key, n, middle=1, size=.2):
        tensors[key] = plain, (n,), (middle + rng.normal(0, size, n)).astype('<f4' if plain == F32 else '<f2').tobytes()
    tensors = {}
    add('token_embd.weight', (dim, vocab), dense, 1.)
    if two:
        add('output.weight', (dim, vocab), dense, .3)
    vector('output_norm.weight', dim)
    for i in range(layers):
        p, wide = f'blk.{i}.', heads * head
        vector(p + 'attn_norm.weight', dim)
        vector(p + ('post_attention_norm.weight' if oss else 'ffn_norm.weight'), dim)
        for part, sizes in ('q', (dim, wide)), ('k', (dim, kv * head)), ('v', (dim, kv * head)), ('output', (wide, dim)):
            add(f'{p}attn_{part}.weight', sizes, dense)
            if oss:
                vector(f'{p}attn_{part}.bias', sizes[1], 0, .1)
        if oss:
            vector(p + 'attn_sinks.weight', heads, 0, 1)
        else:
            vector(p + 'attn_q_norm.weight', head)
            vector(p + 'attn_k_norm.weight', head)
        if mixed:
            add(p + 'ffn_gate_inp.weight', (dim, experts), router, .1)
            if oss:
                vector(p + 'ffn_gate_inp.bias', experts, 0, .5)
        for part, sizes in ('gate', (dim, hidden)), ('up', (dim, hidden)), ('down', (hidden, dim)):
            if not mixed:
                add(f'{p}ffn_{part}.weight', sizes, dense)
                continue
            add(f'{p}ffn_{part}_exps.weight', (*sizes, experts), inner)
            if oss:
                tensors[f'{p}ffn_{part}_exps.bias'] = F32, (sizes[1], experts), rng.normal(0, .1, sizes[1] * experts).astype('<f4').tobytes()
    q = name + '.'
    meta = {'general.architecture': name, 'general.name': 'A small one', q + 'block_count': layers, q + 'context_length': positions, q + 'embedding_length': dim,
            q + 'feed_forward_length': hidden, q + 'attention.head_count': heads, q + 'attention.head_count_kv': kv, q + 'attention.key_length': head,
            q + 'attention.value_length': head, q + 'attention.layer_norm_rms_epsilon': 1e-5, q + 'rope.freq_base': 150000. if oss else 1e6}
    if edge != 32:
        meta['general.alignment'] = edge
    if mixed:
        meta |= {q + 'expert_count': experts, q + 'expert_used_count': top, q + 'expert_feed_forward_length': hidden}
    if oss:
        meta |= {q + 'attention.sliding_window': window, q + 'rope.scaling.type': 'yarn', q + 'rope.scaling.factor': 32., q + 'rope.scaling.original_context_length': 4096,
                 q + 'rope.scaling.yarn_beta_fast': 32., q + 'rope.scaling.yarn_beta_slow': 1.}
    meta |= words(vocab, OSS if oss else CHAT, CHAT[3:])
    meta |= {'tokenizer.ggml.pre': 'gpt-4o'} if oss else {'tokenizer.ggml.pre': 'qwen2', 'tokenizer.chat_template': THINKS}
    meta = {k: v for k, v in (meta | more).items() if v is not None}
    if not split:
        save(path, meta, tensors, edge)
        return path
    keys, step = list(tensors), -(-len(tensors) // split)
    for i in range(split):
        some = {'split.no': (2, i), 'split.count': (2, split), 'split.tensors.count': (5, len(tensors))}
        save(path.with_name(f'{path.name}-{i + 1:05d}-of-{split:05d}.gguf'), (meta if not i else {}) | some, {k: tensors[k] for k in keys[i * step:(i + 1) * step]}, edge)
    return path.with_name(f'{path.name}-00001-of-{split:05d}.gguf')


def fed(x):
    """The inputs of a product as the engine rounds them: groups of 32 in FP32."""
    top, most = np.abs(x).max(-1, keepdims=True), np.float32(16256)
    return np.rint(x * np.divide(most, top, out=np.zeros_like(top), where=top > 0)).astype('d') * (top / most)


class Slow:
    """What such a model gives, in FP64 with the steps of the engine: inputs of a product with 15 bits and a unit for every 32 of them, bytes in the cache, with
    a unit for every number of a key, queries of 14 bits, and half precision for the vectors before a product. Matrices of ordinary numbers get 8 bits like
    Q8_0. paths: the files of the model. exact: without all these steps."""

    def __init__(self, *paths, exact=False):
        self.exact = exact
        self.files = [File(p) for p in paths]
        m = self.files[0].meta
        self.name = m['general.architecture']
        self.c = {k[len(self.name) + 1:]: v for k, v in m.items() if k.startswith(self.name + '.')}
        self.known = {}

    def w(self, name, part=None):
        if (name, part) not in self.known:
            f = next(f for f in self.files if name in f.at)
            w = f(name, part)
            if self.exact:
                pass
            elif name.startswith('blk') and ('_norm.' in name or '_sinks.' in name):
                w = w.astype('f2').astype('d')
            elif len(f.at[name][1]) > 1 and SIZE[f.at[name][0]][0] == 1 and name.endswith('.weight') and 'ffn_gate_inp' not in name and name != 'token_embd.weight':
                w = self.eight(w)
            self.known[name, part] = w
        return self.known[name, part]

    @staticmethod
    def eight(w):
        x = w.astype('f').reshape(len(w), -1, 32)
        unit = (np.abs(x).max(2, keepdims=True) / np.float32(127)).astype('f2').astype('f')
        by = np.divide(np.float32(1), unit, out=np.zeros_like(unit), where=unit > 0)
        return (np.clip(np.rint(x * by), -127, 127).astype('d') * unit).reshape(w.shape)

    def has(self, name):
        return any(name in f.at for f in self.files)

    def product(self, x, name, part=None):
        w = self.w(name + '.weight', part)
        if self.exact:
            return x @ w.T + (self.w(name + '.bias', part) if self.has(name + '.bias') else 0)
        y = x.astype('f').reshape(len(x), -1, 32)
        out = fed(y).reshape(len(x), -1) @ w.T
        return out + self.w(name + '.bias', part) if self.has(name + '.bias') else out

    def unit(self, x):
        return x / np.sqrt((x * x).mean(-1, keepdims=True) + self.c['attention.layer_norm_rms_epsilon'])

    def units_of_keys(self, i):
        """For every number of the keys of a head its unit, and whether it is one of the four that get a second digit: [heads][numbers]."""
        c, p = self.c, f'blk.{i}.'
        H, G, hd = c['attention.head_count'], c['attention.head_count_kv'], c['attention.key_length']

        def sizes(name, norm):
            bias = self.w(p + name + '.bias') if self.has(p + name + '.bias') else 0
            x = (((self.w(p + name + '.weight') * self.w(p + 'attn_norm.weight'))**2).sum(1) + bias**2).reshape(-1, hd)
            return x / x.mean(1, keepdims=True) * self.w(p + norm)**2 if self.has(p + norm) else x
        pair = lambda x: np.sqrt((x[:, :hd // 2] + x[:, hd // 2:]) / 2)
        K, Q = pair(sizes('attn_k', 'attn_k_norm.weight')), pair(sizes('attn_q', 'attn_q_norm.weight').reshape(G, -1, hd).mean(1))
        unit, large = (K**3 / Q)**.25, np.argsort(np.argsort(-K, 1, 'stable'), 1) < 2
        top = np.where(large, 0, K / unit).max(1, keepdims=True)
        return np.tile(np.where(large, K / 16, unit * top) * 4 / 127, 2), np.tile(large, 2)

    def attention(self, i, x):
        c, p, T = self.c, f'blk.{i}.', len(x)
        H, G, hd = c['attention.head_count'], c['attention.head_count_kv'], c['attention.key_length']
        q, k, v = (self.product(x, p + 'attn_' + n).reshape(T, -1, hd) for n in 'qkv')
        if self.has(p + 'attn_q_norm.weight'):
            q, k = self.unit(q) * self.w(p + 'attn_q_norm.weight'), self.unit(k) * self.w(p + 'attn_k_norm.weight')
        stretch, sharp = None, 1
        if c.get('rope.scaling.type') == 'yarn':
            r = 'rope.scaling.'
            stretch = c[r + 'factor'], c[r + 'original_context_length'], c[r + 'yarn_beta_fast'], c[r + 'yarn_beta_slow']
            sharp = (.1 * np.log(c[r + 'factor']) + 1)**2
        angle = np.arange(T)[:, None, None] * speeds(c['rope.freq_base'], hd, stretch, self.name != 'gpt-oss')

        def turn(y):
            a, b = np.split(y, 2, -1)
            return np.concatenate([a * np.cos(angle) - b * np.sin(angle), b * np.cos(angle) + a * np.sin(angle)], -1)

        def kept(y, unit, limit):
            scale = np.abs(y / unit / limit).max(-1, keepdims=True).astype('f2').astype('d')
            return np.rint(y / unit / scale), scale * unit
        q, k = turn(q), turn(k)
        parts, place = [(q, k)], np.arange(T)[:, None] - np.arange(T)
        if not self.exact:
            v = np.multiply(*kept(v, 1, 127))
            unit, large = self.units_of_keys(i)
            code, step = kept(k, unit, np.where(large, 127 * 128, 127))
            first = np.where(large, np.floor((code + 64) / 128) * 128, code)

            def asked(times):
                # A query gets the units of the keys before it is rounded.
                y = q * np.repeat(unit * times, H // G, 0)
                return np.rint(y / most) * most / np.repeat(unit * times, H // G, 0)
            most = np.abs(q * np.repeat(unit * np.where(large, 128, 1), H // G, 0)).max(-1, keepdims=True) / 8127
            parts = [(asked(np.where(large, 128, 1)), first * step), (asked(1), (code - first) * step)]
        hidden = (place < 0) | (place >= c['attention.sliding_window'] if self.name == 'gpt-oss' and i % 2 == 0 else False)
        y = np.empty((T, H, hd))
        for h in range(H):
            s = np.where(hidden, -np.inf, sum(a[:, h] @ b[:, h * G // H].T for a, b in parts) * sharp / hd**.5)
            if self.has(p + 'attn_sinks.weight'):
                s = np.c_[s, np.full(T, self.w(p + 'attn_sinks.weight')[h])]
            y[:, h] = np.array([softmax(r) for r in s])[:, :T] @ v[:, h * G // H]
        return self.product(y.reshape(T, -1), p + 'attn_output')

    def units(self, x, name, part=None):
        """The hidden units of an expert, or of a layer without experts, and what they give."""
        g, u = (self.product(x, name.format(n), part) for n in ('gate', 'up'))
        if self.name == 'gpt-oss':
            g = np.minimum(g, BOUND)
            y = g / (1 + np.exp(-STEEP * g)) * (np.clip(u, -BOUND, BOUND) + 1)
        else:
            y = g / (1 + np.exp(-g)) * u
        return self.product(y, name.format('down'), part)

    def run(self, ids):
        """The last state after every token. routes: the experts of every layer [layers][tokens, top]."""
        with np.errstate(all='ignore'):  # numpy on a Mac complains about products that are right
            return self.passes(ids)

    def passes(self, ids):
        x, self.routes = self.w('token_embd.weight')[np.asarray(ids)], []
        for i in range(self.c['block_count']):
            p = f'blk.{i}.'
            x = x + self.attention(i, self.unit(x) * self.w(p + 'attn_norm.weight'))
            y = self.unit(x) * self.w(p + ('ffn_norm.weight' if self.has(p + 'ffn_norm.weight') else 'post_attention_norm.weight'))
            if not self.has(p + 'ffn_gate_inp.weight'):
                x = x + self.units(y, p + 'ffn_{}')
                continue
            score = y @ self.w(p + 'ffn_gate_inp.weight').T + (self.w(p + 'ffn_gate_inp.bias') if self.has(p + 'ffn_gate_inp.bias') else 0)
            best = np.argsort(-score, 1, 'stable')[:, :self.c['expert_used_count']]
            share = np.array([softmax(r) for r in np.take_along_axis(score, best, 1)])
            self.routes.append(np.sort(best, 1))
            for e in np.unique(best):
                row, slot = np.nonzero(best == e)
                x[row] += self.units(y[row], p + 'ffn_{}_exps', int(e)) * share[row, slot, None]
        return self.unit(x) * self.w('output_norm.weight')

    def scores(self, h):
        w = self.w('output.weight' if self.has('output.weight') else 'token_embd.weight')
        if not self.has('output.weight') and any(SIZE[f.at['token_embd.weight'][0]][0] == 1 for f in self.files if 'token_embd.weight' in f.at):
            w = self.eight(w)
        with np.errstate(all='ignore'):
            return h @ w.T
