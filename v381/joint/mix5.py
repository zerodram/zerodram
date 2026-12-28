"""mix5.py OUT TAG[:LAYERS]...: a copy of gpt-oss-20b (it shares the unchanged parts with the original file on the disk) with the light experts of these folders, the others exact but marked"""
import json, time; from lib5 import *
out = sys.argv[1]; assert out.startswith(S + '/t/joint/'); subprocess.run(['rm', '-f', out], check=True); subprocess.run(['cp', '-c', SRC, out], check=True); assert os.stat(out).st_nlink == 1 and os.stat(out).st_ino != os.stat(SRC).st_ino; os.chmod(out, 0o644)
MOST = float(os.environ.get('MOST', 10.58e6)); f = Exact(); new = f.entry.copy(); t0 = time.time(); light = {}
for spec in sys.argv[2:]:
    tag, _, some = spec.partition(':')
    for l in ([int(x) for x in some.split(',')] if some else range(L)):
        for e in range(E):
            p = S + f'/t/joint/ex/{tag}/{l}-{e}'
            if os.path.exists(p) and os.path.getsize(p) <= MOST: light[l, e] = p
with open(out, 'r+b') as g:
    total = 0
    for l in range(L):
        for e in range(E):
            x = f.entry[l * E + e]; at = int(x['at']) & (1 << 43) - PAGE
            if (l, e) in light: b = open(light[l, e], 'rb').read(); assert len(b) <= x['bytes'] + PAGE; g.seek(at); g.write(b)
            else: b = f.raw(l, e).copy(); u = b[:8].view('<f4'); u *= -1; assert (u < 0).all(); g.seek(at); g.write(b[:16].tobytes()); b = b.tobytes()
            new[l * E + e]['bytes'], new[l * E + e]['check'] = len(b), checksum(b); total += len(b)
    g.seek(f.more[8]); g.write(new.tobytes()); more = list(f.more); more[-1] |= JOINT; g.seek(0); g.write(struct.pack(HEADER, *f.h) + struct.pack('<' + MORE, *more))
seal(out, f.more[3], checksum); print(f'{out}: {len(light)} light experts, all together {total / 1e9:.2f} GB, {time.time() - t0:.0f} s')
