"""eyes.py PICKLE OUT: writes the file of the eye"""
import sys, struct, hashlib, ctypes, pickle, os; W0 = os.environ['S'] + '/t/'; sys.path[:0] = [W0 + 'eye/work', W0 + 'zl4', W0 + 'eye/tree/python']
import numpy as np, vit, ours; from vit import T; from zerodram.large import blocks
from zerodram.core import library
R, out = pickle.load(open(sys.argv[1], 'rb')), sys.argv[2]; MODEL = W0 + 'pair/models/qwen4-35b.zdram'; crc = library().zd_checksum; crc.restype = ctypes.c_uint32; crc.argtypes = [ctypes.c_void_p, ctypes.c_int64]
f = open(out, 'wb'); f.write(b'\0' * 16384); parts = []
def even(n): f.write(b'\0' * (-f.tell() % n))
def part(vectors, matrices):  # vectors: scale, shift. matrices: (q, kind, in, out, bias, to)
    even(64); start = f.tell(); body = bytearray(); at = []
    def put(a, n=4): body.extend(b'\0' * (-len(body) % n)); p = len(body); body.extend(np.ascontiguousarray(a).tobytes()); return start + p
    v = [put(x) if x is not None else 0 for x in vectors]
    for q, kind, a, c, b, to in matrices:
        k, n = q.shape; m = [k, n, put(a.astype('<f4')), put(c.astype('<f4')), put(b.astype('<f4')), put(to.astype('<u2')), 0]; body.extend(b'\0' * (-len(body) % 4)); m[6] = start + len(body); body.extend(bytes(n // 32 * 4)); body.extend(b'\0' * (-len(body) % 64))
        data, place = blocks(q, kind, np.zeros((n // 32, 0), 'u1'), len(body)); body[m[6] - start:m[6] - start + len(place) * 4] = place.astype('<u4').tobytes(); body.extend(data.tobytes()); at.append(m)
    while len(at) < 2: at.append([0] * 7)
    f.write(body); parts.append(struct.pack('<4q', start, start + len(body), *v) + b''.join(struct.pack('<2i5q', *m) for m in at) + struct.pack('<2I', crc(bytes(body), len(body)), 0))
k = T('patch_embed.proj.weight'); w = (k[:, :, 0] + k[:, :, 1]).reshape(1152, 768).T.astype('f4'); c = (np.abs(w).max(0) / 500).astype('f4'); a = np.ones(768, 'f4'); q, kind = ours.rounded(w, None, a, c, .5); assert ours.valid(q, kind); v = q * .25 * c; print('patches', f'{ours.size(kind, 768, 1152) * 8 / w.size:.1f} bits, error {np.sqrt(((v - w) ** 2).sum() / (w ** 2).sum()):.5f}')
part([None, T('pos_embed.weight').astype('<f2')], [(q, kind, a * .25, c, T('patch_embed.proj.bias'), np.arange(1152))])
for l in range(27): b = f'blocks.{l}.'; n = lambda i: [T(b + f'norm{i}.weight').astype('<f4'), T(b + f'norm{i}.bias').astype('<f4')]; part(n(1), [R[b + 'attn.qkv'], R[b + 'attn.proj']]); part(n(2), [R[b + 'mlp.linear_fc1'], R[b + 'mlp.linear_fc2']])
part([T('merger.norm.weight').astype('<f4'), T('merger.norm.bias').astype('<f4')], [R['merger.linear_fc1'], R['merger.linear_fc2']]); size = f.tell()
def head(digest): return struct.pack('<8sq10i3i2f6f', b'ZDEYES01', size, 1152, 16, 27, 4320, 2048, 16, 2, 48, 64, 1024, 248053, 248056, 248054, 1e-6, 1e4, .5, .5, .5, .5, .5, .5) + model + digest
model = open(MODEL, 'rb').read(4096)[int(os.environ.get('AT', 216)):][:32]; tail = lambda d: head(d) + b'\0' * (168 - len(head(d))) + b''.join(parts) + bytes(136 * (96 - len(parts))); h = tail(bytes(32)); f.seek(0); f.write(tail(hashlib.sha256(h).digest())); f.close(); print(out, size, 'bytes')
