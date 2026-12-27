import sys, subprocess
src = open('ops.py').read(); exec(src.split("A, B, F = ")[0])
M = 512
def go(name, I, f, macs):
    p = Package(); O = f(p); n = 'd/op.mlpackage'; p.save(n, I, O)
    q = subprocess.run(['./run2', n, '3', '.3', str(macs / 1e9)], capture_output=True, text=True); l = q.stdout.strip().split('\n')
    print('%-60s' % name, l[-1][:100], 'NOT THERE' if any(' on ' in t and 'Neural' not in t for t in l) else '', flush=True)
def plain(P, R, K, C):
    go('%d products at once, %d rows x %d x %d' % (P, R, K, C), dict(x=(1, P, R, K), w=(1, P, K, C)), lambda p: {mm(p, 'x', 'w', (1, P, R, C), 'y'): (1, P, R, C)}, P * R * K * C)

# four experts at once, 1024 rows each, the first product in parts
for parts in (1, 2, 4, 8): plain(4 * parts, 1024, D // parts, 2 * M)
for parts in (2, 4): plain(8 * parts, 512, D // parts, 2 * M)
for parts in (1, 2): plain(4 * parts, 1024, M // parts, D)
for P, R in ((8, 1024), (16, 256), (16, 512), (32, 128), (16, 64), (32, 64)):
    plain(P, R, D, 2 * M); plain(P, R, M, D)
