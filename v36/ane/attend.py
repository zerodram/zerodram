import sys, subprocess
exec(open('gates.py').read().split('for batch in 0, 1:')[0])
def run(name, I, f, macs):
    p = Package(); O = f(p); n = f'd/at.mlpackage'
    p.save(n, I, O)
    r = subprocess.run(['./run2', n, '3', '.3', '1'], capture_output=True, text=True)
    l = r.stdout.strip().split('\n')
    away = sorted({x.split(' on ')[0] for x in l if ' on ' in x and 'Neural' not in x})
    import re
    t = re.search(r'([\d.]+) ms', l[-1])
    ms = float(t.group(1)) if t else 0
    print('%-52s' % name, l[-1].split(',')[0][:60], '%.2f T/s' % (macs / ms / 1e9 if ms else 0), 'NOT THERE ' + str(away) if away else '', flush=True)
def red(p, kind, x, s, name=None): return p.op(kind, dict(x=x, axes=p.ints([3]), keep_dims=p.flag(True)), F16, s[:3] + (1,), name=name)
def plain(H, Q, C, d=64):
    s, one = (1, H, Q, C), (1, H, Q, 1)
    def f(p):
        a = mm(p, 'q', 'k', s)
        m = red(p, 'reduce_max', a, s, 'm')
        e = p.op('exp', dict(x=bi(p, 'sub', a, m, s)), F16, s)
        z = red(p, 'reduce_sum', e, s, 'z')
        return {mm(p, e, 'v', (1, H, Q, d), 'y'): (1, H, Q, d), m: one, z: one}
    return f
def soft(H, Q, C, d=64):
    s, one = (1, H, Q, C), (1, H, Q, 1)
    def f(p):
        a = mm(p, 'q', 'k', s)
        m = red(p, 'reduce_max', a, s, 'm')
        e = p.op('softmax', dict(x=a, axis=p.int(3)), F16, s)
        z = red(p, 'reduce_max', e, s, 'z')
        return {mm(p, e, 'v', (1, H, Q, d), 'y'): (1, H, Q, d), m: one, z: one}
    return f
def only(H, Q, C, d=64):
    s, one = (1, H, Q, C), (1, H, Q, 1)
    def f(p):
        e = p.op('softmax', dict(x=mm(p, 'q', 'k', s), axis=p.int(3)), F16, s)
        return {mm(p, e, 'v', (1, H, Q, d), 'y'): (1, H, Q, d)}
    return f
def bare(H, Q, C, d=64):
    s = (1, H, Q, C)
    return lambda p: {mm(p, mm(p, 'q', 'k', s), 'v', (1, H, Q, d), 'y'): (1, H, Q, d)}
if __name__ == '__main__':
    for H, Q, C in (8, 128, 2048), (8, 512, 2048), (8, 1024, 1024), (1, 1024, 4096), (8, 256, 4096), (1, 128, 1024):
        I = dict(q=(1, H, Q, 64), k=(1, H, 64, C), v=(1, H, C, 64))
        for nm, g in ('two products', bare), ('softmax', only), ('softmax, two maxima', soft), ('max, exp, sum', plain):
            run(f'{H} x {Q} x {C}: {nm}', I, g(H, Q, C), H * Q * C * 128)
