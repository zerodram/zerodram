"""swap.py EXACT LIGHT OUT: the parts of the exact file that every word needs, with the experts of the lighter one. OUT is a clone of EXACT, the lighter experts stand in the places of the exact ones.
swap.py EXACT LIGHT OUT L:M,..   and the matrices M (0: queries, keys, values, 1: what follows the heads) of the layers L of the lighter file are taken from it"""
import sys, os, struct, time, numpy as np
sys.argv, args = [sys.argv[0], ''], sys.argv[1:]
exec(open(os.environ['S'] + '/t/v2/mend2.py').read().split("begin = time.time()")[0])
begin = time.time(); A, B, C = args[:3]; fa, ha, ma, da = head(A); fb, hb, mb, db = head(B); assert ha[4:7] == hb[4:7] and mb[-1] & 16 and not ma[-1] & 16
light = np.flatnonzero(db['bytes'] < .99 * da['bytes']); clone(A, C); new = da.copy(); at = ha[11]; assert at % PAGE == 0
with open(C, 'r+b') as f:
    for i in range(len(da)):
        if i in set(light.tolist()): continue
        b = record(fa, da[i]); u = np.frombuffer(b, '<f4', 2).copy(); assert (u > 0).all(); b[:8] = (-u).astype('<f4').tobytes(); f.seek(int(da['at'][i]) & MASK); f.write(b[:8]); new[i]['check'] = checksum(bytes(b))
    for i in light:  # in the place of the exact one: the first table ends where the first expert begins
        b = record(fb, db[i]); assert len(b) <= da['bytes'][i]; f.seek(int(da['at'][i]) & MASK); f.write(b); new[i] = (int(da['at'][i]), len(b), checksum(bytes(b)))
    size = ha[11]
    f.seek(ma[8]); f.write(new.tobytes()); f.seek(struct.calcsize(HEADER) + struct.calcsize('<' + MORE) - 4); w = struct.unpack('<I', struct.pack('<I', ma[-1]))[0]; f.write(struct.pack('<I', w | 16))
finish(C, ma[3]); packed = ma[3] + (-(-new['bytes'].astype('i8') // PAGE) * PAGE).sum(); print(len(light), 'lighter experts, ', f'{size / 1e9:.3f} GB, {packed / 1e9:.3f} GB when packed, {time.time() - begin:.0f} s')
