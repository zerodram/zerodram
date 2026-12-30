"""Draws src/windows/zerodram.ico, the logo for Windows: python3 tools/icon.py"""
import struct
import zlib
from pathlib import Path

import numpy as np

SIZES = 16, 20, 24, 32, 40, 48, 64, 128, 160, 192, 256
MORE = 8  # points per pixel and direction


def drawn(n):
    """RGBA with n x n pixels. The logo has 16 x 16 units."""
    at = (np.arange(n * MORE) + .5) * 16 / (n * MORE)
    y, x = np.meshgrid(at, at, indexing='ij')

    def square(left, top, side, round_):  # with round corners: where is it?
        a, b = np.abs(x - left - side / 2) - side / 2 + round_, np.abs(y - top - side / 2) - side / 2 + round_
        return np.hypot(np.maximum(a, 0), np.maximum(b, 0)) <= round_

    o = np.zeros((n * MORE, n * MORE, 4))
    ground = square(0, 0, 16, 3.5)
    down = (y / 16)[..., None]
    o[..., :3] = (0x28, 0x6b, 0x50) * (1 - down) + (0x15, 0x3a, 0x2c) * down
    o[..., 3] = ground * 255
    for i in range(9):
        tile = square(3 + 3.7 * (i % 3), 3 + 3.7 * (i // 3), 2.6, .5)
        o[tile, :3] = (0xf0, 0xc2, 0x5c) if i in (0, 2, 4, 6) else (0x5d, 0x8f, 0x7c)
    full = o[..., 3:] / 255
    colours = (o[..., :3] * full).reshape(n, MORE, n, MORE, 3).sum((1, 3))
    share = full.reshape(n, MORE, n, MORE, 1).sum((1, 3))
    return np.rint(np.concatenate([colours / np.maximum(share, 1e-9), share * 255 / MORE**2], 2)).astype(np.uint8)


def png(p):
    n = len(p)
    part = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rows = b''.join(b'\0' + r.tobytes() for r in p)
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', n, n, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(rows, 9)) + part(b'IEND', b'')


def bitmap(p):  # from the last row to the first, then a mask that nobody needs
    n = len(p)
    return struct.pack('<3I2H6I', 40, n, 2 * n, 1, 32, 0, 0, 0, 0, 0, 0) + p[::-1, :, [2, 1, 0, 3]].tobytes() + bytes((n + 31) // 32 * 4 * n)


if __name__ == '__main__':
    pictures = [(png if n > 64 else bitmap)(drawn(n)) for n in SIZES]
    at, head = 6 + 16 * len(SIZES), struct.pack('<3H', 0, 1, len(SIZES))
    for n, p in zip(SIZES, pictures):
        head += struct.pack('<4B2H2I', n % 256, n % 256, 0, 0, 1, 32, len(p), at)
        at += len(p)
    file = Path(__file__).parents[1] / 'src/windows/zerodram.ico'
    file.write_bytes(head + b''.join(pictures))
    print(file, at, 'bytes')
