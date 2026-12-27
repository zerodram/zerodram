import sys, subprocess
src = open('ops.py').read(); exec(src.split("A, B, F = ")[0])
def prod(r, k, c, batch=0):
    x, w, y = ((1, batch, r, k), (1, batch, k, c), (1, batch, r, c)) if batch else ((1, 1, r, k), (1, 1, k, c), (1, 1, r, c))
    p = Package(); mm(p, 'x', 'w', y, 'y'); n = 'd/op.mlpackage'; p.save(n, dict(x=x, w=w), {'y': y})
    g = max(1, batch) * r * k * c / 1e9
    q = subprocess.run(['./run2', n, '3', '.2', str(g)], capture_output=True, text=True); l = q.stdout.strip().split('\n')
    print('%d x %d x %d x %d' % (batch, r, k, c), l[-1][:100], 'NOT THERE' if any(' on ' in t and 'Neural' not in t for t in l) else '', flush=True)
for a in ((1024, 2048, 4128), (1024, 2048, 6176), (1024, 2048, 12352), (2048, 2048, 4128), (2048, 2048, 6176), (512, 2048, 12352), (1024, 4096, 2048), (2048, 4096, 2048), (1024, 2048, 2048), (2048, 2048, 288), (1024, 2080, 1024), (1024, 512, 2048)): prod(*a)
for a in ((2048, 2048, 288, 4), (1024, 2048, 288, 4), (2048, 256, 2048, 4), (1024, 2048, 1024, 4), (1024, 1024, 2048, 2), (1024, 2048, 1024, 2)): prod(*a)
