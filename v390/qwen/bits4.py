"""bits4.py MODEL: bytes of every kind of matrix of a Qwen4 file. The panels of the dense part lie one after the other, so the next place says where a panel ends"""
import struct, sys
import numpy as np
f = open(sys.argv[1], 'rb'); top = f.read(4096)
H = struct.Struct('<8s12qq2f10q2f2i32s'); M = struct.Struct('<4qq2f2qfI'); Y = struct.Struct('<q2Q12i')
h = H.unpack_from(top); layers, dim, small = h[4], h[5], h[12]; m = M.unpack_from(top, H.size); y = Y.unpack_from(top, H.size + M.size)
print('size of the parts', H.size, M.size, Y.size, 'head', m, 'hybrid', y)
at = y[0]; mask = y[1] | y[2] << 64; looks = [l for l in range(layers) if mask >> l & 1]
def read(p, n): f.seek(p); return f.read(n)
L = struct.Struct('<' + 'q2f' * 8 + 'q'); rec = [L.unpack(read(at + l * L.size, L.size)) for l in range(layers)]
trees = sorted((r[3 * i], l, i) for l, r in enumerate(rec) for i in range(8) if r[3 * i])
print(len(trees), 'matrices', trees[:4])
places = []  # (place, layer, matrix)
for k, (p, l, i) in enumerate(trees):
    end = trees[k + 1][0] if k + 1 < len(trees) else p + 4 * 1024
    n = min((end - p) // 4, 4096); a = np.frombuffer(read(p, 4 * n), '<u4').astype('i8') * 16
    # the directory of a matrix is followed by padding or the next item: places grow within a matrix
    good = 1
    while good < n and a[good] > a[good - 1] and a[good] < small: good += 1
    places += [(int(x), l, i) for x in a[:good]]
places.sort(); P = np.array(places); size = np.diff(np.r_[P[:, 0], P[-1, 0] + int(np.median(np.diff(P[-40:, 0])))])
out = {}
for (p, l, i), s in zip(places, size): out.setdefault((l in looks, i), {}).setdefault(l, []).append(int(s))
total = 0
for k in sorted(out):
    v = out[k]; b = [sum(x) for x in v.values()]; n = [len(x) for x in v.values()]; total += sum(b)
    print('attention ' if k[0] else 'recurrence', 'matrix', k[1], 'layers', len(v), 'panels', sorted(set(n))[:4], 'columns', 32 * int(np.median(n)), f'MB per layer {np.mean(b) / 1e6:.2f}, all {sum(b) / 1e6:.1f} MB', 'largest panel', max(max(x) for x in v.values()))
print('all', total / 1e6, 'MB; small part ends at', small / 1e6)
