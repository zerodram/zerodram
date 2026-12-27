import sys, subprocess
exec(open('gates.py').read().split('for batch in 0, 1:')[0])
def run(name, I, f):
    p = Package(); O = f(p); n = f'd/op.mlpackage'
    p.save(n, I, O)
    r = subprocess.run(['./run2', n, '3', '.15', '1'], capture_output=True, text=True)
    l = r.stdout.strip().split('\n')
    away = sorted({x.split(' on ')[0] for x in l if ' on ' in x and 'Neural' not in x})
    print('%-44s' % name, l[-1].split(',')[0][:120], 'NOT THERE ' + str(away) if away else '', flush=True)
A, B, F = (1, R, 4, D), (1, 4, R, D), (1, 1, R, 4 * D)
for nm, s, t in ('rows as channels', A, (1, 1, 4, D)), ('branches as channels', B, (1, 4, 1, D)), ('flat', F, (1, 1, 1, 4 * D)):
    run(nm + ': one product', dict(h=s, a=t), lambda p: {bi(p, 'mul', 'h', 'a', s, 'y'): s})
    run(nm + ': three products', dict(h=s, a=t), lambda p: {bi(p, 'mul', bi(p, 'mul', bi(p, 'mul', 'h', 'a', s), 'a', s), 'a', s, 'y'): s})
    run(nm + ': tanh', dict(h=s), lambda p: {p.op('tanh', dict(x='h'), F16, s, name='y'): s})
for nm, s in ('rows as channels', A), ('branches as channels', B):
    o = s[:3] + (1,)
    run(nm + ': reduce_sum_square', dict(h=s), lambda p: {p.op('reduce_sum_square', dict(x='h', axes=p.ints([3]), keep_dims=p.flag(True)), F16, o, name='y'): o})
    run(nm + ': reduce_l2_norm', dict(h=s), lambda p: {p.op('reduce_l2_norm', dict(x='h', axes=p.ints([3]), keep_dims=p.flag(True)), F16, o, name='y'): o})
    run(nm + ': mul, reduce_sum', dict(h=s), lambda p: {p.op('reduce_sum', dict(x=bi(p, 'mul', 'h', 'h', s), axes=p.ints([3]), keep_dims=p.flag(True)), F16, o, name='y'): o})
    run(nm + ': rows times numbers', dict(h=s, q=o), lambda p: {bi(p, 'mul', 'h', 'q', s, 'y'): s})
run('sum of the branches (axis 2)', dict(h=A), lambda p: {p.op('reduce_sum', dict(x='h', axes=p.ints([2]), keep_dims=p.flag(True)), F16, (1, R, 1, D), name='y'): (1, R, 1, D)})
run('sum of the branches (axis 1)', dict(h=B), lambda p: {p.op('reduce_sum', dict(x='h', axes=p.ints([1]), keep_dims=p.flag(True)), F16, (1, 1, R, D), name='y'): (1, 1, R, D)})
run('reshape flat to rows', dict(h=F, a=(1, 1, 4, D)), lambda p: {bi(p, 'mul', shape(p, 'h', A), 'a', A, 'y'): A})
run('reshape rows to flat', dict(h=A, a=(1, 1, 1, 4 * D)), lambda p: {bi(p, 'mul', shape(p, 'h', F), 'a', F, 'y'): F})
run('rsqrt', dict(h=(1, 4, R, 1)), lambda p: {p.op('rsqrt', dict(x='h', epsilon=c0(p, 1e-6)), F16, (1, 4, R, 1), name='y'): (1, 4, R, 1)})
run('batch of four products 288', dict(h=B, w=(1, 4, D, 288)), lambda p: {mm(p, 'h', 'w', (1, 4, R, 288), 'y'): (1, 4, R, 288)})
run('batch of four products from 256', dict(h=(1, 1, R, 256), w=(1, 4, 256, D)), lambda p: {mm(p, 'h', 'w', B, 'y'): B})
