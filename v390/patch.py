"""patch.py FILE.zdram MEND.npz [router=1]: writes the numbers of mend.py into a file that make.py has made. Nothing gets longer: for every lighter expert the unit of the scales and the biases of its second matrix change,
and with router=1 the matrix of the scores of the experts, with steps that need no more room than before. Then all checksums are made again. Without ENGINE and ZERODRAM_LIBRARY it does not run, see make.py"""
import os, struct, sys, time
ENGINE = os.environ.get('ENGINE', '/content/z'); sys.path[:0] = [ENGINE + '/python', ENGINE + '/large']
import numpy as np
from zerodram.convert import HEADER, LAYER, halves, seal, side
from zerodram.large import MORE, PAGE, blocks, checksum
from gptoss import even
start = time.time(); log = lambda *a: print(f'{time.time() - start:6.1f} s ', *a, flush=True); path, d = sys.argv[1], np.load(sys.argv[2]); router = 'router=1' in sys.argv; D, R, TOP = 2880, 32, 16 + 2 * 2880
f = open(path, 'r+b'); raw = f.read(4096); h = struct.unpack_from(HEADER, raw); more = struct.unpack_from('<' + MORE, raw, struct.calcsize(HEADER)); layers, count, far, table = h[4], more[1], more[3], more[8]; assert h[1:3] == (10, 2) and (layers, count, h[5]) == (24, 32, D)
f.seek(table); entry = np.frombuffer(f.read(16 * layers * count), [('at', '<i8'), ('bytes', '<u4'), ('check', '<u4')]).copy(); many = 0; far_off = []
for l in range(layers):
    for e in range(count):
        if f'v{l}-{e}' not in d: continue
        i = l * count + e; at, size = int(entry['at'][i]) & (1 << 43) - PAGE, int(entry['bytes'][i]); f.seek(at); b = bytearray(f.read(size)); assert checksum(bytes(b)) == entry['check'][i]
        unit = np.frombuffer(b, '<f4', 4).copy(); assert unit[1] > 0, 'this expert has not been made lighter'; place = np.frombuffer(b, '<u4', 270, TOP)[180:].astype('i8') * 16 - 128; v = float(d[f'v{l}-{e}'])
        old = np.concatenate([np.frombuffer(b, '<f2', R, p + 64) for p in place]).astype('d') * unit[3]; new, u = halves(v * (old - d[f'z{l}-{e}']) + d[f'm{l}-{e}']); far_off.append(np.abs(new * u - (v * (old - d[f'z{l}-{e}']) + d[f'm{l}-{e}'])).max()); unit[1] *= v; unit[3] = u; b[:16] = unit.tobytes()
        for k, p in enumerate(place): b[p + 64:p + 128] = new[k * R:(k + 1) * R].tobytes()
        entry['check'][i] = checksum(bytes(b)); f.seek(at); f.write(b); many += 1
f.seek(table); f.write(entry.tobytes()); log(many, 'experts, largest error of a bias', f'{max(far_off):.2e}')
if router:
    from make import G, MODEL, HERE
    w = G.Weights(MODEL); seen = dict(np.load(HERE + '/inputs.npz')); step = struct.calcsize(LAYER)
    for l in range(layers):
        p = h[23] + l * step; f.seek(p); rec = list(struct.unpack(LAYER, f.read(step))); tree, unit, base = rec[6:9]; f.seek(tree); place = struct.unpack('<I', f.read(4))[0] * 16 - 128; ze = seen[f'e{l}'][0].astype('d')
        def packed(x, b, fine): q, kind, scale = even(x, fine); (c, u), (y, v) = halves(scale), halves(b); return blocks(q, kind, side(c, y))[0], u, v, (q * scale)
        x, y = w(f'model.layers.{l}.mlp.router.weight').astype('d').T, w(f'model.layers.{l}.mlp.router.bias').astype('d'); was, u, v, _ = packed(x, y + ze @ x, .005); f.seek(place); assert f.read(len(was)) == was.tobytes(), 'the matrix is not where it should be'
        up = u / unit; new, fine = None, .005; x, y = d[f'r{l}'].astype('d'), d[f'rb{l}'].astype('d')
        while new is None or len(new) > len(was): new, u2, v2, back = packed(x, y + ze @ x, fine); fine *= 1.02
        f.seek(place); f.write(new.tobytes().ljust(len(was), b'\0')); rec[7:9] = u2 / up, v2; f.seek(p); f.write(struct.pack(LAYER, *rec)); log(l, f'router: {len(was)} bytes before, {len(new)} now, rounded with {fine / 1.02:.4f}, relative error {np.sqrt(((back - x)**2).sum() / (x**2).sum()):.4f}')
f.flush(); os.fsync(f.fileno()); f.close(); seal(path, far, checksum); log('done', os.path.getsize(path))
