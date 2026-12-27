import sys, subprocess
src = open('ops.py').read(); exec(src.split("A, B, F = ")[0])
M = 512
def go(name, I, f, macs):
    p = Package(); O = f(p); n = 'd/op.mlpackage'; p.save(n, I, O)
    q = subprocess.run(['./run2', n, '3', '.2', str(macs / 1e9)], capture_output=True, text=True); l = q.stdout.strip().split('\n')
    print('%-60s' % name, l[-1][:100], 'NOT THERE' if any(' on ' in t and 'Neural' not in t for t in l) else '', flush=True)
def hidden(p, t, R, old):
    s, o = (1, 1, R, 2 * M), (1, 1, R, M)
    if old: t = bi(p, 'add', bi(p, 'mul', bi(p, 'mul', t, 'r', s), 's', s), 'b', s)
    g, u = cut(p, t, [0, 0, 0, 0], list(o)), cut(p, t, [0, 0, 0, M], list(o))
    if old: return bi(p, 'sub', bi(p, 'mul', silu(p, g, o), u, o), 'm', o)
    a = bi(p, 'mul', g, u, o)                       # g is half of the gate: g u (1 + tanh g)
    return bi(p, 'add', a, bi(p, 'mul', a, un(p, 'tanh', g, o), o), o)
def variant(R, split, old, split2=1):
    I = dict(v=(1, split2, M // split2, D))
    if old: I.update(r=(1, 1, R, 1), s=(1, 1, 1, 2 * M), b=(1, 1, 1, 2 * M), m=(1, 1, 1, M))
    k = D // split
    I['x'], I['w'] = (1, split, R, k), (1, split, k, 2 * M)
    def f(p):
        t = mm(p, 'x', 'w', (1, split, R, 2 * M))
        s = (1, 1, R, 2 * M)
        if split == 2: t = bi(p, 'add', cut(p, t, [0, 0, 0, 0], list(s)), cut(p, t, [0, 1, 0, 0], list(s)), s)
        if split > 2: t = p.op('reduce_sum', dict(x=t, axes=p.ints([1]), keep_dims=p.flag(True)), F16, s)
        return {mm(p, hidden(p, t, R, old), 'v', (1, 1, R, D), 'y'): (1, 1, R, D)}
    go('rows %d, inputs in %d parts%s' % (R, split, ', as now' if old else ''), I, f, R * (D * 2 * M + M * D))
for R in 1024, 256:
    variant(R, 1, 1); variant(R, 1, 0); variant(R, 2, 0); variant(R, 4, 0); variant(R, 8, 0)
