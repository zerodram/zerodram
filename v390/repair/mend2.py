"""Exact experts for a lighter file of gpt-oss (blocks of src/joint.hpp beside those of src/fours.hpp).
mend2.py all EXACT LIGHT ALL       a copy of LIGHT (APFS clone: shares its place on the disk) with the exact records of all lighter experts behind it, and ALL.npz with both directories
mend2.py pick ALL OUT LIST.npy     another clone, whose directory has the exact record for these experts (numbers layer * 32 + expert)
mend2.py pack IN OUT               the same model without the records that nobody uses, the first expert of the directory (the table of the input words ends where it begins), then those that are used most"""
import os, struct, subprocess, sys, time, numpy as np
S = os.environ['S']; sys.path.insert(0, S + '/big/joint/python')
from zerodram.convert import HEADER, FIRST
from zerodram.large import MORE, checksum, finish
PAGE, MASK, TYPE = 16384, (1 << 43) - 16384, [('at', '<i8'), ('bytes', '<u4'), ('check', '<u4')]
def head(p):
    f = open(p, 'rb'); top = f.read(FIRST); h, more = struct.unpack_from(HEADER, top), struct.unpack_from('<' + MORE, top, struct.calcsize(HEADER)); f.seek(more[8]); d = np.frombuffer(f.read(16 * h[4] * more[1]), TYPE).copy(); return f, h, more, d
def clone(a, b):
    assert not os.path.exists(b), b + ' is there'; subprocess.run(['cp', '-c', a, b], check=True); os.chmod(b, 0o644)
def record(f, e): f.seek(int(e['at']) & MASK); b = bytearray(f.read(int(e['bytes']))); assert checksum(bytes(b)) == e['check'], 'an expert is damaged'; return b
begin = time.time(); way = sys.argv[1]
if way == 'all':
    A, B, C = sys.argv[2:5]; fa, ha, ma, da = head(A); fb, hb, mb, db = head(B); assert ha[4:7] == hb[4:7] and mb[-1] & 16 and not ma[-1] & 16, 'two files of the same model, and only the second one has lighter experts'
    light = np.flatnonzero(db['bytes'] < .99 * da['bytes']); print(len(light), 'lighter experts'); clone(B, C); new = db.copy(); at = hb[11]; assert at % PAGE == 0
    with open(C, 'r+b') as f:
        for i in light:
            b = record(fa, da[i]); u = np.frombuffer(b, '<f4', 2).copy(); assert (u > 0).all(); b[:8] = (-u).astype('<f4').tobytes(); f.seek(at); f.write(b)
            new[i] = (at | int(db['at'][i]) & PAGE - 1, len(b), checksum(bytes(b))); end = at + len(b); at = -(-end // PAGE) * PAGE
        size = -(-(end + 1024) // PAGE) * PAGE; f.seek(end); f.write(bytes(size - end)); f.seek(88); f.write(struct.pack('<q', size)); f.truncate(size)
    finish(C, mb[3]); np.savez(C + '.npz', old=db, new=new, light=light); print(f'{size / 1e9:.3f} GB, {time.time() - begin:.0f} s')
elif way == 'pick':
    A, B, L = sys.argv[2:5]; d = np.load(A + '.npz'); f, h, more, now = head(A); f.close(); clone(A, B); e = d['old'].copy(); L = np.load(L); at0 = int((e['at'] & MASK).argmin()); print('the first one in the file stays lighter:', at0, bool(e['bytes'][at0] < 1.2e7)) if at0 in L else None; L = L[L != at0]; e[L] = d['new'][L]  # the table of the input words ends where the first expert begins
    with open(B, 'r+b') as f: f.seek(more[8]); f.write(e.tobytes())
    finish(B, more[3]); print(B.rsplit('/')[-1], (e['bytes'] > .99 * e['bytes'].max()).sum(), 'exact experts,', f'{(more[3] + (-(-e["bytes"].astype("i8") // PAGE) * PAGE).sum()) / 1e9:.3f} GB when packed, {time.time() - begin:.0f} s')
elif way == 'pack':
    A, B = sys.argv[2:4]; f, h, more, d = head(A); assert not os.path.exists(B); order = np.argsort(-(d['at'] & PAGE - 1), kind='stable'); order = np.concatenate([[0], order[order > 0]]); new = d.copy(); far = int((np.load(S + '/t/v2/all.zdram.npz')['old']['at'] & MASK).min())  # behind the table of the input words
    with open(B + '.tmp', 'w+b') as g:
        f.seek(0); left = far
        while left: b = f.read(min(1 << 24, left)); g.write(b); left -= len(b)
        at = far
        for i in order: b = record(f, d[i]); g.seek(at); g.write(b); new[i]['at'] = at | int(d['at'][i]) & PAGE - 1; end = at + len(b); at = -(-end // PAGE) * PAGE
        size = -(-(end + 1024) // PAGE) * PAGE; g.seek(end); g.write(bytes(size - end)); g.seek(88); g.write(struct.pack('<q', size)); g.seek(more[8]); g.write(new.tobytes()); g.truncate(size)
    finish(B + '.tmp', more[3]); os.replace(B + '.tmp', B); print(f'{size / 1e9:.3f} GB, {time.time() - begin:.0f} s')
