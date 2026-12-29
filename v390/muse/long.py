"""Reading a long text with and without the neural engine. long.py MODEL LAYERS TOKENS [FLAGS]"""
import sys, time, resource
sys.path[:0] = ['python']
import numpy as np
import zerodram as zd
path, L, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
flags = int(sys.argv[4]) if len(sys.argv) > 4 else 64
with zd.Model(path, 0, flags) as m:
    for turn in range(2):
        with m.session(max(4096, n + 64)) as s:
            ids = np.random.default_rng(turn).integers(0, 1024, n)
            a = time.perf_counter()
            h = s.append(ids)
            x = time.perf_counter() - a
            print(f'flags {flags}: {n} tokens in {x:.2f} s, 52 layers {n / (x / L * 52):.0f} words/s; helped {m.stats().get("neural")}; most memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.0f} MB', np.linalg.norm(h), flush=True)
