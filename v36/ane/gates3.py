src = open('gates2.py').read(); exec(src.split("for part in 'norm'")[0])
for r in 64, 128, 256, 512:
    R = r; S1 = (1, 1, R, 1)
    for part in 'down', 'up', 'all':
        I = {}
        def f(p, part=part):
            i, o = gate(p, part); I.update(i); return o
        go('rows %d gate %s (per 1024 rows: x %d)' % (r, part, 1024 // r), I, f)
