import sys, subprocess
src = open('ops.py').read(); exec(src.split("A, B, F = ")[0])
M = 512
def go(name, I, f, macs):
    p = Package(); O = f(p); n = 'd/op.mlpackage'; p.save(n, I, O)
    q = subprocess.run(['./run2', n, '3', '.3', str(macs / 1e9)], capture_output=True, text=True); l = q.stdout.strip().split('\n')
    print('%-60s' % name, l[-1][:100], 'NOT THERE' if any(' on ' in t and 'Neural' not in t for t in l) else '', flush=True)
def plain(P, R, K, C):
    go('%d products at once, %d rows x %d x %d' % (P, R, K, C), dict(x=(1, P, R, K), w=(1, P, K, C)), lambda p: {mm(p, 'x', 'w', (1, P, R, C), 'y'): (1, P, R, C)}, P * R * K * C)

# one expert, many rows: the first product in parts, then the second
for R in (1024, 2048, 4096):
    for parts in (2, 4): plain(parts, R, D // parts, 2 * M)
    for parts in (1, 2): plain(parts, R, M // parts, D)
# few rows
for P, R, parts in ((8, 512, 2), (8, 512, 4), (8, 256, 2), (8, 256, 4), (8, 128, 1), (8, 128, 2), (8, 64, 1), (8, 64, 2)): plain(P * parts, R, D // parts, 2 * M)
for P, R in ((8, 256), (8, 128), (8, 64)): plain(P, R, M, D)
