"""make5.py ROUNDED OUT.zdram: gpt-oss-20b with the experts that round4.py has written to ROUNDED.data"""
import json, time; from lib5 import *
name, out = sys.argv[1:3]; assert out.startswith(S + '/t/joint/'); f = Exact(); done = json.load(open(name + '.json')); assert len(done) == L * E; t0 = time.time()
place = f.entry['at'] & (1 << 43) - PAGE; start = int(place.min()); far, directory = f.more[3], f.more[8]; assert start % PAGE == 0 and far <= start
new = f.entry.copy(); d = np.array([x[:3] for x in done], 'i8'); new['at'] = (start + d[:, 0]) | (f.entry['at'] & PAGE - 1); new['bytes'], new['check'] = d[:, 1], d[:, 2]
with open(out, 'w+b') as g, open(name + '.data', 'rb') as data:
    for a in range(0, start, 1 << 24): g.write(os.pread(f.a, min(1 << 24, start - a), a))
    while b := data.read(1 << 24): g.write(b)
    size = (start + int(d[-1, 0] + d[-1, 1]) + 1024 + PAGE - 1) // PAGE * PAGE; g.truncate(size)
    g.seek(directory); g.write(new.tobytes())
    h, more = list(f.h), list(f.more); h[11] = size; assert h[11 - 0] == size and f.h[11] == os.fstat(f.a).st_size; more[-1] = more[-1] & ~FOURS | JOINT
    g.seek(0); g.write(struct.pack(HEADER, *h) + struct.pack('<' + MORE, *more))
seal(out, far, checksum); print(f'{out}: {size / 1e9:.3f} GB, before {f.h[11] / 1e9:.3f}, bits {np.mean([x[3] for x in done]):.3f}, {time.time() - t0:.0f} s')
