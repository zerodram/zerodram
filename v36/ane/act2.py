import sys, subprocess, numpy as np
from mil import *
R, C = 1024, 2048
x = np.sort(np.random.default_rng(1).uniform(-14, 14, R * C)).astype('f2').reshape(R, C)
x.tofile('d/x.bin'); np.eye(C, dtype='f2').tofile('d/w.bin')
X = x.astype('f8')
want = X / (1 + np.exp(-X))
def half(p, v): return p.const(F16, (1, 1, 1, 1), halves(np.full((1, 1, 1, 1), v)))
def silu(p, s): return p.op('silu', dict(x=X0), F16, s)
def sig(p, s): return p.op('mul', dict(x=X0, y=p.op('sigmoid', dict(x=X0), F16, s)), F16, s)
def viaexp(p, s):
    e = p.op('exp', dict(x=p.op('mul', dict(x=X0, y=half(p, -1)), F16, s)), F16, s)
    return p.op('real_div', dict(x=X0, y=p.op('add', dict(x=e, y=half(p, 1)), F16, s)), F16, s)
def tanh(p, s):
    t = p.op('tanh', dict(x=p.op('mul', dict(x=X0, y=half(p, .5)), F16, s)), F16, s)
    return p.op('mul', dict(x=p.op('mul', dict(x=X0, y=half(p, .5)), F16, s), y=p.op('add', dict(x=t, y=half(p, 1)), F16, s)), F16, s)
def exp2(p, s):
    e = p.op('exp2', dict(x=p.op('mul', dict(x=X0, y=half(p, -1.4426950408889634)), F16, s)), F16, s)
    return p.op('mul', dict(x=X0, y=p.op('inverse', dict(x=p.op('add', dict(x=e, y=half(p, 1)), F16, s), epsilon=half(p, 0)), F16, s)), F16, s)
for f in (silu, sig, viaexp, tanh):
    p, s = Package(), (1, 1, R, C)
    X0 = p.op('matmul', dict(x='x', y='w', transpose_x=p.flag(False), transpose_y=p.flag(False)), F16, s)
    y = p.op('matmul', dict(x=f(p, s), y='w', transpose_x=p.flag(False), transpose_y=p.flag(False)), F16, s, name='y')
    n = f'd/{f.__name__}.mlpackage'
    p.save(n, {'x': s, 'w': (1, 1, C, C)}, {'y': s})
    for unit in '31':
        r = subprocess.run(['./exact', n, 'd/x.bin', 'd/w.bin', 'd/y.bin', unit], capture_output=True, text=True)
        if r.returncode: print(f.__name__, unit, r.stdout[:200]); continue
        y = np.fromfile('d/y.bin', 'f2').reshape(R, C).astype('f8')
        e = np.abs(y - want)
        big = np.abs(X) < 6
        print(f.__name__, {'3': 'NE ', '1': 'GPU'}[unit], 'rms %.6f max %.6f' % (np.sqrt((e**2).mean()), e.max()), 'relative to the rms of the values %.6f' % np.sqrt((e[big]**2).mean() / (want[big]**2).mean()), 'at', X.ravel()[e.argmax()])
