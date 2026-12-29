"""join.py EXACT LIGHT LIST.npy OUT: the lighter file of gpt-oss with the exact experts of the list (numbers layer * 32 + expert) in place of its own ones, in one step. ZERODRAM_LIBRARY and PYTHONPATH as always.
The table of the input words ends where the first expert of the directory begins, so that one comes first and stays as it is. Behind it those that are used most. The result of mend2.py all, pick, pack, byte by byte"""
import os, struct, sys, time, numpy as np
from zerodram.convert import FIRST, HEADER
from zerodram.large import MORE, checksum, finish
PAGE, MASK, TYPE = 16384, (1 << 43) - 16384, [('at', '<i8'), ('bytes', '<u4'), ('check', '<u4')]
def head(path):
    f = open(path, 'rb'); top = f.read(FIRST); h, more = struct.unpack_from(HEADER, top), struct.unpack_from('<' + MORE, top, struct.calcsize(HEADER)); f.seek(more[8]); return f, h, more, np.frombuffer(f.read(16 * h[4] * more[1]), TYPE)
def record(f, e): f.seek(int(e['at']) & MASK); b = bytearray(f.read(int(e['bytes']))); assert checksum(bytes(b)) == e['check'], 'an expert is damaged'; return b
begin = time.time(); A, B, L, OUT = sys.argv[1:5]; fa, ha, ma, da = head(A); fb, hb, mb, db = head(B); assert ha[4:7] == hb[4:7] and mb[-1] & 16 and not ma[-1] & 16, 'two files of the same model, and only the second one has lighter experts'
use = db['at'] & PAGE - 1; new = db.copy(); order = np.argsort(-use, kind='stable'); order = np.concatenate([[0], order[order > 0]]); real = set(np.load(L).tolist()) - {0}; at = int((db['at'] & MASK).min()); assert at == int(db['at'][0]) & MASK
with open(OUT + '.tmp', 'w+b') as g:
    fb.seek(0); left = at
    while left: b = fb.read(min(1 << 24, left)); g.write(b); left -= len(b)
    for i in order:
        if int(i) in real:
            b = record(fa, da[i])
            if db['bytes'][i] < .99 * da['bytes'][i]: u = np.frombuffer(b, '<f4', 2).copy(); assert (u > 0).all(); b[:8] = (-u).astype('<f4').tobytes()  # below zero: an exact one
            else: b = record(fb, db[i])
        else: b = record(fb, db[i])
        g.seek(at); g.write(b); new[i] = (at | int(use[i]), len(b), checksum(bytes(b))); end = at + len(b); at = -(-end // PAGE) * PAGE
    size = -(-(end + 1024) // PAGE) * PAGE; g.seek(end); g.write(bytes(size - end)); g.seek(88); g.write(struct.pack('<q', size)); g.seek(mb[8]); g.write(new.tobytes()); g.truncate(size)
finish(OUT + '.tmp', mb[3]); os.replace(OUT + '.tmp', OUT); print(f'{size:,} bytes, {(new["bytes"] > .99 * new["bytes"].max()).sum()} exact experts, {time.time() - begin:.0f} s')
