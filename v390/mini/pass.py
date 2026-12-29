"""How long passes with some rows take. pass.py MODEL [LAYERS] [THREADS]"""
import sys, time
sys.path[:0] = ['python']
import numpy as np
import zerodram as zd
path, L = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 7
rng = np.random.default_rng(0)
with zd.Model(path, *([int(sys.argv[3])] if len(sys.argv) > 3 else [])) as m:
    ROWS = 1, 2, 3, 4, 5, 6, 8, 12, 16
    t = {k: [] for k in ROWS}
    with m.session(4096) as s:
        s.append(rng.integers(0, 1024, 300))
        for turn in range(12):
            for k in ROWS:
                ids = rng.integers(0, 1024, k)
                a = time.perf_counter()
                s.append(ids)
                t[k].append(time.perf_counter() - a)
        for k in ROWS:
            x = np.median(t[k][2:]) * 1000
            print(f'{k:2d} rows: {x:6.2f} ms, {x / L:5.2f} ms for a layer, 28 layers {x / L * 28:6.1f} ms, {k / (x / L * .028):5.1f} words/s if all are right')
    with m.session(4096) as s:
        for k in 128, 256, 512:
            a = time.perf_counter()
            s.append(rng.integers(0, 1024, k))
            x = time.perf_counter() - a
            print(f'{k} rows of a text: {x * 1000:.0f} ms, 28 layers {k / (x / L * 28):.0f} words/s')
