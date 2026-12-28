import sys, time, numpy as np, subprocess, struct, os
import vit
def bmp(path):  # any picture as rows of rgb, through the converter of macOS
    out = os.environ['S'] + '/t/eye/work/x.bmp'; subprocess.run(['sips', '-s', 'format', 'bmp', path, '--out', out], capture_output=True, check=True); d = open(out, 'rb').read(); os.remove(out)
    at, = struct.unpack('<I', d[10:14]); w, h, _, bits = struct.unpack('<iiHH', d[18:30]); n = bits // 8; row = (w * n + 3) // 4 * 4; a = np.frombuffer(d, np.uint8, row * abs(h), at).reshape(abs(h), row)[:, :w * n].reshape(abs(h), w, n)
    a = a[::-1] if h > 0 else a; return a[..., 2::-1].copy()
if __name__ == '__main__':
    x = bmp(sys.argv[1]); print(x.shape); t = time.time(); v, r, c = vit.see(x); print(f'{time.time() - t:.2f} s', v.shape, r, c, 'rms', float(np.sqrt((v ** 2).mean())), 'finite', bool(np.isfinite(v).all())); np.save(sys.argv[2], v)
