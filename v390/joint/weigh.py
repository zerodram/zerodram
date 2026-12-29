"""weigh.py MODEL MEMORY(GB, 0: none) [ROWS,..]: the time of all products of a pass, with the blocks of the file and with blocks that have all their bits (random numbers, SHARE of them with a bit more)"""
import ctypes as C, os, sys, time
import numpy as np, zerodram as zd
path, gb = sys.argv[1], float(sys.argv[2]); rows = [int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else '1,2,4').split(',')]
with zd.Model(path, 0, 0, int(gb * 1e9)) as m:
    f = m.dll.zd_weigh; f.argtypes = [C.c_void_p, C.c_int, C.c_double, C.c_int, C.c_int, C.POINTER(C.c_double)]
    ptr = m.h
    for turn in range(2):
        for r in rows:
            for way, more in [(0, 0)] + [(1, float(x)) for x in (sys.argv[4] if len(sys.argv) > 4 else ".2,.3").split(",")]:
                o = (C.c_double * 4)(); assert not f(ptr, way, more, r, 25, o); ms, b, w, least = o
                print(f'{r} rows, {"trellis" if not way else f"all bits, {more:.1f} more"}: {ms:7.2f} ms (least {least:.2f}), {b / 1e6:7.1f} MB, {8 * b / w:.2f} bits, {b / ms / 1e6:6.1f} GB/s, {w * r / ms / 1e9:.2f} T products/s', flush=True)
        time.sleep(3)
