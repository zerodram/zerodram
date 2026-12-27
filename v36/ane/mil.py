"""Writes a Core ML package with one or several products of a matrix and many rows, without any library but numpy."""
import json, os, struct, sys, uuid
import numpy as np

def varint(n):
    o = b''
    n &= (1 << 64) - 1
    while True:
        b = n & 127
        n >>= 7
        o += bytes([b | (128 if n else 0)])
        if not n: return o
def num(f, n): return varint(f << 3) + varint(n)
def sub(f, b):
    if isinstance(b, str): b = b.encode()
    return varint(f << 3 | 2) + varint(len(b)) + b
def entry(f, k, v): return sub(f, sub(1, k) + sub(2, v))

BOOL, STRING, F16, F32, I8, I32, U8 = 1, 2, 10, 11, 21, 23, 31
def tensor(dt, shape): return sub(1, num(1, dt) + num(2, len(shape)) + b''.join(sub(3, sub(1, num(1, s))) for s in shape))
def value(dt, shape, body): return sub(2, tensor(dt, shape)) + body
def text(s): return value(STRING, (), sub(3, sub(1, sub(4, sub(1, s)))))
def ints(v): return value(I32, (len(v),), sub(3, sub(1, sub(2, sub(1, b''.join(varint(x) for x in v))))))
def one(v): return value(I32, (), sub(3, sub(1, sub(2, sub(1, varint(v))))))
def flag(v): return value(BOOL, (), sub(3, sub(1, sub(3, sub(1, varint(int(v)))))))
def halves(v):
    v = np.asarray(v, 'f2')
    return value(F16, v.shape, sub(3, sub(1, sub(7, sub(1, v.tobytes())))))

class Package:
    KIND = {np.dtype('f2'): (1, F16), np.dtype('f4'): (2, F32), np.dtype('u1'): (3, U8), np.dtype('i1'): (4, I8)}
    def __init__(self):
        self.ops, self.blob, self.count, self.names = [], bytearray(64), 0, 0
    def name(self, p='v'):
        self.names += 1
        return f'{p}_{self.names}'
    def op(self, kind, inputs, dt, shape, attributes=(), name=None):
        name = name or self.name(kind)
        args = b''.join(entry(2, k, sub(1, sub(1, v))) if isinstance(v, str) else
                        entry(2, k, b''.join(sub(1, sub(1, x)) for x in v)) for k, v in inputs.items())
        at = entry(5, 'name', text(name)) + b''.join(entry(5, k, v) for k, v in attributes)
        self.ops.append(sub(1, kind) + args + sub(3, sub(1, name) + sub(2, tensor(dt, shape))) + at)
        return name
    def const(self, dt, shape, v): return self.op('const', {}, dt, shape, [('val', v)])
    def ints(self, v): return self.const(I32, (len(v),), ints(v))
    def text(self, s): return self.const(STRING, (), text(s))
    def int(self, v): return self.const(I32, (), one(v))
    def flag(self, v): return self.const(BOOL, (), flag(v))
    def store(self, a):
        kind, dt = self.KIND[a.dtype]
        at = len(self.blob)
        self.blob += struct.pack('<IIQQQ', 0xDEADBEEF, kind, a.nbytes, at + 64, 0) + bytes(32) + a.tobytes()
        self.blob += bytes(-len(self.blob) % 64)
        self.count += 1
        return dt, value(dt, a.shape, sub(5, sub(1, '@model_path/weights/weight.bin') + num(2, at)))
    def weights(self, a):
        dt, v = self.store(a)
        return self.const(dt, a.shape, v)
    def linear(self, x, q, scale, rows, name=None):
        """x [1, in, 1, rows], q [out, in] int8, scale [out]."""
        o, i = q.shape
        d, s = self.store(q.reshape(o, i, 1, 1)), self.store(np.asarray(scale, 'f2').reshape(o, 1, 1, 1))
        w = self.op('constexpr_blockwise_shift_scale', dict(data=self.const(d[0], (o, i, 1, 1), d[1]), scale=self.const(s[0], (o, 1, 1, 1), s[1])), F16, (o, i, 1, 1))
        return self.op('conv', dict(x=x, weight=w, strides=self.ints([1, 1]), pad_type=self.text('valid'), pad=self.ints([0, 0, 0, 0]),
                                    dilations=self.ints([1, 1]), groups=self.int(1)), F16, (1, o, 1, rows), name=name)
    def save(self, path, inputs, outputs):
        """inputs {name: shape}, outputs {name: shape}, all half precision."""
        feature = lambda n, s: sub(1, n) + sub(3, sub(5, sub(1, b''.join(varint(x) for x in s)) + num(2, 65552)))
        about = b''.join(sub(1, feature(n, s)) for n, s in inputs.items()) + b''.join(sub(10, feature(n, s)) for n, s in outputs.items())
        block = b''.join(sub(2, n) for n in outputs) + b''.join(sub(3, o) for o in self.ops)
        function = b''.join(sub(1, sub(1, n) + sub(2, tensor(F16, s))) for n, s in inputs.items()) + sub(2, 'CoreML8') + entry(3, 'CoreML8', block)
        program = num(1, 1) + entry(2, 'main', function)
        model = num(1, 9) + sub(2, about) + sub(502, program)
        d = path + '/Data/com.apple.CoreML'
        os.makedirs(d + '/weights', exist_ok=True)
        open(d + '/model.mlmodel', 'wb').write(model)
        self.blob[:8] = struct.pack('<II', self.count, 2)
        open(d + '/weights/weight.bin', 'wb').write(self.blob)
        a, b = str(uuid.uuid4()).upper(), str(uuid.uuid4()).upper()
        json.dump(dict(fileFormatVersion='1.0.0', rootModelIdentifier=a, itemInfoEntries={
            a: dict(author='com.apple.CoreML', description='CoreML Model Specification', name='model.mlmodel', path='com.apple.CoreML/model.mlmodel'),
            b: dict(author='com.apple.CoreML', description='CoreML Model Weights', name='weights', path='com.apple.CoreML/weights')}),
            open(path + '/Manifest.json', 'w'))

if __name__ == '__main__':
    path, inner, outer, rows, count = sys.argv[1], *map(int, sys.argv[2:6])
    rng, p = np.random.default_rng(1), Package()
    outs = {}
    for k in range(count):
        q = np.clip(np.round(rng.standard_normal((outer, inner)) * 30), -127, 127).astype('i1')
        n = p.linear('x', q, np.full(outer, 1 / 30 / inner ** .5), rows, name=f'y{k}')
        outs[n] = (1, outer, 1, rows)
    p.save(path, {'x': (1, inner, 1, rows)}, outs)
    print(path, len(p.blob) // 2 ** 20, 'MB', inner * outer * rows * count / 1e9, 'GMAC')
