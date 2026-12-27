"""Time of the two products of P experts with R rows each, first one in 4 parts (or 2, 1), for every shape."""
import sys, subprocess, json
src = open('ops.py').read(); exec(src.split("A, B, F = ")[0])
M = 512
def ms(P, R, K, C):
    p = Package(); I = dict(x=(1, P, R, K), w=(1, P, K, C)); O = {mm(p, 'x', 'w', (1, P, R, C), 'y'): (1, P, R, C)}
    n = 'd/op.mlpackage'; p.save(n, I, O)
    q = subprocess.run(['./run2', n, '3', '.06', '1'], capture_output=True, text=True); l = q.stdout.strip().split('\n')
    if any(' on ' in t and 'Neural' not in t for t in l): return None
    return float(l[-1].split(' ms')[0].split()[-1])
rows = [int(a) for a in sys.argv[2:]]
o = {}
for R in rows:
    for P in (1, 2, 4, 8, 16):
        if P * R > 4096: continue
        a = {k: ms(P * k, R, D // k, 2 * M) for k in ((4, 1) if P * R <= 1024 else (4,))}
        b = {k: ms(P * k, R, M // k, D) for k in (1,)}
        o['%d %d' % (P, R)] = (a, b)
        print(P, R, a, b, flush=True)
json.dump(o, open(sys.argv[1], 'w'))
