import sys, subprocess
src = open('ops.py').read(); exec(src.split("A, B, F = ")[0])
M = 512
def go(name, I, f, macs):
    p = Package(); O = f(p); n = 'd/op.mlpackage'; p.save(n, I, O)
    q = subprocess.run(['./run2', n, '3', '.3', str(macs / 1e9)], capture_output=True, text=True); l = q.stdout.strip().split('\n')
    print('%-60s' % name, l[-1][:100], 'NOT THERE' if any(' on ' in t and 'Neural' not in t for t in l) else '', flush=True)
def plain(P, R, K, C):
    go('%d products at once, %d rows x %d x %d' % (P, R, K, C), dict(x=(1, P, R, K), w=(1, P, K, C)), lambda p: {mm(p, 'x', 'w', (1, P, R, C), 'y'): (1, P, R, C)}, P * R * K * C)
for P, R in ((1, 2048), (2, 2048), (1, 1024), (2, 1024), (4, 1024), (4, 512), (8, 512), (8, 256)):
    plain(P, R, D, 2 * M); plain(P, R, M, D)
