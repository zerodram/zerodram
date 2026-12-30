"""wide.py IN.gguf OUT.gguf: the same model with 16 bits for every matrix that has 8 (Q8_0 becomes F16), as Ollama's and Unsloth's files of gpt-oss have them"""
import fcntl, os, struct, sys
import numpy as np
src, dst = sys.argv[1:3]; f = open(src, 'rb'); b = f.read(24 << 20); p = 24
magic, version, tensors, pairs = struct.unpack('<4sIQQ', b[:24])
SIZE = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
def text(p): n, = struct.unpack_from('<Q', b, p); return b[p + 8:p + 8 + n].decode(), p + 8 + n
def skip(p, t):
    if t == 8: return text(p)[1]
    if t == 9:
        k, n = struct.unpack_from('<IQ', b, p); p += 12
        if k != 8: return p + SIZE[k] * n
        for _ in range(n): p = text(p)[1]
        return p
    return p + SIZE[t]
align = 32
for _ in range(pairs):
    k, p = text(p); t, = struct.unpack_from('<I', b, p); p += 4
    if k == 'general.alignment': align, = struct.unpack_from('<I', b, p)
    p = skip(p, t)
head, T = b[:p], []
for _ in range(tensors):
    k, p = text(p); n, = struct.unpack_from('<I', b, p); d = struct.unpack_from(f'<{n}Q', b, p + 4); t, at = struct.unpack_from('<IQ', b, p + 4 + 8 * n); p += 16 + 8 * n; T.append((k, d, t, at))
data = -(-p // align) * align
def size(d, t):
    n = int(np.prod(d)); return {0: 4 * n, 1: 2 * n, 8: n // 32 * 34, 39: n // 32 * 17}[t]
o, new, at = bytearray(), [], 0
for k, d, t, was in T:
    to = 1 if t == 8 else t; new.append((k, d, t, was, to, at)); o += struct.pack('<Q', len(k.encode())) + k.encode() + struct.pack(f'<I{len(d)}QIQ', len(d), *d, to, at); at = -(-(at + size(d, to)) // align) * align
g = open(dst, 'wb'); fcntl.fcntl(f, 48, 1); fcntl.fcntl(g, 48, 1); g.write(head + o); g.write(bytes(-(g.tell()) % align)); start = g.tell()
for k, d, t, was, to, at in new:
    g.seek(start + at); left, f_at = size(d, t), data + was
    while left:
        n = min(left, 34 << 20); x = os.pread(f.fileno(), n, f_at); assert len(x) == n; f_at += n; left -= n
        if t == 8:
            y = np.frombuffer(x, np.uint8).reshape(-1, 34); unit = y[:, :2].copy().view(np.float16).astype(np.float32); x = (y[:, 2:].view(np.int8) * unit).astype(np.float16).tobytes()
        g.write(x)
g.truncate(max(start + at + size(d, to), g.tell())); g.close()
print(tensors, 'tensors,', sum(t == 8 for _, _, t, _ in T), 'widened,', os.path.getsize(dst), 'bytes', {t: sum(x[2] == t for x in T) for t in {x[2] for x in T}})
