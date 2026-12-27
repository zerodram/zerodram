import sys, subprocess, numpy as np
from mil import *
R, D, W3 = 1024, 2048, 4128
no = lambda p: p.flag(False)
def mm(p, x, w, s, name=None): return p.op('matmul', dict(x=x, y=w, transpose_x=no(p), transpose_y=no(p)), F16, s, name=name)
def bi(p, k, x, y, s, name=None): return p.op(k, dict(x=x, y=y), F16, s, name=name)
def un(p, k, x, s): return p.op(k, dict(x=x), F16, s)
def c(p, v): return p.const(F16, (1, 1, 1, 1), halves(np.full((1, 1, 1, 1), v)))
def cut(p, x, at, size): return p.op('slice_by_size', dict(x=x, begin=p.ints(at), size=p.ints(size)), F16, tuple(size))
def shape(p, x, s): return p.op('reshape', dict(x=x, shape=p.ints(s)), F16, tuple(s))
def silu(p, x, s):
    h = bi(p, 'mul', x, c(p, .5), s)
    return bi(p, 'mul', h, bi(p, 'add', un(p, 'tanh', h, s), c(p, 1), s), s)
def sigmoid(p, x, s):
    h = bi(p, 'mul', x, c(p, .5), s)
    return bi(p, 'mul', bi(p, 'add', un(p, 'tanh', h, s), c(p, 1), s), c(p, .5), s)
def gate(p, batch, out):
    I = dict(h=(1, 1, R, 4 * D), n1=(1, 1, 4, D), z1=(1, 1, 4, D), w=(1, 1, 4, D), s=(1, 1, 1, D), s1=(1, 1, 1, 288), b1=(1, 1, 1, 288), s2=(1, 1, 4, D), b2=(1, 1, 4, D), w2=(1, 1, 256, 4 * D))
    B = (1, R, 4, D)
    h = shape(p, 'h', B)
    q = p.op('reduce_sum_square', dict(x=h, axes=p.ints([3]), keep_dims=p.flag(True)), F16, (1, R, 4, 1))
    q = p.op('rsqrt', dict(x=q, epsilon=c0(p, 1e-6)), F16, (1, R, 4, 1))
    v = bi(p, 'mul', h, q, B)
    t = bi(p, 'sub', bi(p, 'mul', v, 'n1', B), 'z1', B)
    if batch: # four products with one branch each, then their sum
        I['w1'] = (1, 4, D, 288)
        t = p.op('transpose', dict(x=t, perm=p.ints([0, 2, 1, 3])), F16, (1, 4, R, D))
        d = p.op('reduce_sum', dict(x=mm(p, t, 'w1', (1, 4, R, 288)), axes=p.ints([1]), keep_dims=p.flag(True)), F16, (1, 1, R, 288))
    else:
        I['w1'] = (1, 1, 4 * D, 288)
        d = mm(p, shape(p, t, (1, 1, R, 4 * D)), 'w1', (1, 1, R, 288))
    d = bi(p, 'add', bi(p, 'mul', d, 's1', (1, 1, R, 288)), 'b1', (1, 1, R, 288))
    share = sigmoid(p, cut(p, d, [0, 0, 0, 256], [1, 1, R, 4]), (1, 1, R, 4))
    m = silu(p, cut(p, d, [0, 0, 0, 0], [1, 1, R, 256]), (1, 1, R, 256))
    u = shape(p, mm(p, m, 'w2', (1, 1, R, 4 * D)), B)
    u = sigmoid(p, bi(p, 'add', bi(p, 'mul', u, 's2', B), 'b2', B), B)
    y = bi(p, 'mul', bi(p, 'mul', u, v, B), 'w', B)
    y = p.op('reduce_sum', dict(x=y, axes=p.ints([2]), keep_dims=p.flag(True)), F16, (1, R, 1, D))
    y = shape(p, y, (1, 1, R, D))
    O = {bi(p, 'mul', share, c(p, 2), (1, 1, R, 4), name='after'): (1, 1, R, 4)}
    if out == 0: O[bi(p, 'sub', y, 's', (1, 1, R, D), name='y')] = (1, 1, R, D)
    else:
        y = bi(p, 'sub', y, 's', (1, 1, R, D))
        for i in range(out):
            I[f'w3{i}'] = (1, 1, D, W3)
            O[mm(p, y, f'w3{i}', (1, 1, R, W3), name=f'o{i}')] = (1, 1, R, W3)
    return I, O
def c0(p, v): return p.const(F16, (), value(F16, (), sub(3, sub(1, sub(7, sub(1, np.float16(v).tobytes()))))))
for batch in 0, 1:
    for out in 0, 3:
        p = Package()
        I, O = gate(p, batch, out)
        n = f'd/gate{batch}{out}.mlpackage'
        p.save(n, I, O)
        macs = R * (4 * D * 288 + 256 * 4 * D + out * D * W3) / 1e9
        r = subprocess.run(['./run2', n, '3', '.5', str(macs)], capture_output=True, text=True)
        l = r.stdout.strip().split('\n')
        away = sorted({x.split(' on ')[0] for x in l if ' on ' in x and 'Neural' not in x})
        print(batch, out, l[-1][:200], 'not there:', away, r.stderr[-300:] if r.returncode else '')
