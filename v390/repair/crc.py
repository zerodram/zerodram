"""crc.py FILE: is every expert of a file of kind 2 where the directory says, and undamaged?"""
import os, struct, sys, numpy as np
from zerodram.convert import HEADER, FIRST
from zerodram.large import MORE, checksum
PAGE, MASK = 16384, (1 << 43) - 16384
p = sys.argv[1]; f = open(p, 'rb'); top = f.read(FIRST); h, more = struct.unpack_from(HEADER, top), struct.unpack_from('<' + MORE, top, struct.calcsize(HEADER)); f.seek(more[8]); d = np.frombuffer(f.read(16 * h[4] * more[1]), [('at', '<i8'), ('bytes', '<u4'), ('check', '<u4')]); n = os.path.getsize(p); bad = []
for i, e in enumerate(d):
    a = int(e['at']) & MASK; f.seek(a); b = f.read(int(e['bytes']))
    if len(b) != e['bytes'] or checksum(b) != e['check'] or a % PAGE: bad.append(i)
a = d['at'] & MASK; o = np.argsort(a); gap = a[o][1:] - (a[o] + d['bytes'][o])[:-1]
print(p.rsplit('/', 1)[-1], n, 'size in the file', h[11], 'far', more[3], 'wrong:', bad[:10], len(bad), 'first', o[0], int(a.min()), 'smallest gap', int(gap.min()), 'largest', int(gap.max()), 'end', int((a + d['bytes']).max()), 'left', n - int((a + d['bytes']).max()))
