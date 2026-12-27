import sys, subprocess
src = open('ops.py').read(); exec(src.split("A, B, F = ")[0])
S1 = (1, 1, R, 1)
def go(name, I, f, macs=1e9):
    p = Package(); O = f(p); n = 'd/op.mlpackage'; p.save(n, I, O)
    q = subprocess.run(['./run2', n, '3', '.2', str(macs / 1e9)], capture_output=True, text=True); l = q.stdout.strip().split('\n')
    print('%-60s' % name, l[-1][:100], 'NOT THERE' if any(' on ' in t and 'Neural' not in t for t in l) else '', flush=True)
def sums(p, x, s, axis, how):
    o = list(s); o[axis] = 1; o = tuple(o)
    return p.op('reduce_sum', dict(x=x, axes=p.ints([axis]), keep_dims=p.flag(True)), F16, o)
# The branches are four inputs of their own: [1, 1, R, D] each.
def gate(p, part):
    I = {}
    F = (1, 1, R, D)
    ts, vs = [], []
    for k in range(4):
        I[f'h{k}'] = F; I[f'n{k}'] = (1, 1, 1, D); I[f'z{k}'] = (1, 1, 1, D)
        q = sums(p, bi(p, 'mul', f'h{k}', f'h{k}', F), F, 3, 0)
        q = p.op('rsqrt', dict(x=q, epsilon=c0(p, 1e-6)), F16, S1)
        v = bi(p, 'mul', f'h{k}', q, F); vs.append(v)
        ts.append(bi(p, 'sub', bi(p, 'mul', v, f'n{k}', F), f'z{k}', F))
    if part == 'norm': return I, {ts[0]: F, ts[1]: F, ts[2]: F, ts[3]: F}
    d = None
    for k in range(4):
        I[f'w1{k}'] = (1, 1, D, 288)
        y = mm(p, ts[k], f'w1{k}', (1, 1, R, 288))
        d = y if d is None else bi(p, 'add', d, y, (1, 1, R, 288))
    I['s1'] = I['b1'] = (1, 1, 1, 288)
    d = bi(p, 'add', bi(p, 'mul', d, 's1', (1, 1, R, 288)), 'b1', (1, 1, R, 288))
    if part == 'down': return I, {d: (1, 1, R, 288)}
    share = sigmoid(p, cut(p, d, [0, 0, 0, 256], [1, 1, R, 4]), (1, 1, R, 4))
    m = silu(p, cut(p, d, [0, 0, 0, 0], [1, 1, R, 256]), (1, 1, R, 256))
    if part == 'mid': return I, {m: (1, 1, R, 256), share: (1, 1, R, 4)}
    y = None
    for k in range(4):
        I[f'w2{k}'] = (1, 1, 256, D); I[f's2{k}'] = I[f'b2{k}'] = I[f'w{k}'] = (1, 1, 1, D)
        u = mm(p, m, f'w2{k}', F)
        u = bi(p, 'add', bi(p, 'mul', u, f's2{k}', F), f'b2{k}', F)
        if part != 'nosig': u = sigmoid(p, u, F)
        u = bi(p, 'mul', bi(p, 'mul', u, vs[k], F), f'w{k}', F)
        y = u if y is None else bi(p, 'add', y, u, F)
    I['s'] = (1, 1, 1, D)
    y = bi(p, 'sub', y, 's', F)
    O = {share: (1, 1, R, 4), y: F}
    if part == 'all':
        del O[y]
        for i in range(3):
            I[f'w3{i}'] = (1, 1, D, W3)
            O[mm(p, y, f'w3{i}', (1, 1, R, W3))] = (1, 1, R, W3)
    return I, O
for part in 'norm', 'down', 'mid', 'nosig', 'up', 'all':
    I = {}
    def f(p, part=part):
        i, o = gate(p, part); I.update(i); return o
    go('gate ' + part, I, f)
