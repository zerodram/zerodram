"""How much detail is lost when a picture gets fewer pieces? Local contrast that is gone, block by block."""
import os
import sys, math, numpy as np, warnings; warnings.filterwarnings('ignore'); np.seterr(all='ignore'); sys.path.insert(0, os.environ['S'] + '/t/eye/work')
import vit, look
def ppm(p):
    d = open(p, 'rb').read(); a = d.split(b'\n', 3); w, h = map(int, a[1].split()); return np.frombuffer(a[3], np.uint8, w * h * 3).reshape(h, w, 3)
def res(x, H, W): h, w = x.shape; return vit.weights(h, H) @ x @ vit.weights(w, W).T
def grid(h, w, n):
    H, W = vit.sides(h, w, least=65536, most=n * 1024); return H, W
def measure(rgb, n, B=32):
    g = rgb.astype(float) @ [.299, .587, .114]; h, w = g.shape; H, W = grid(h, w, n)
    if H * W >= h * w: return 0, 0, 0, (H, W)
    b = res(np.clip(np.rint(res(g, H, W)), 0, 255), h, w); k, l = h // B, w // B; cut = lambda a: a[:k * B, :l * B].reshape(k, B, l, B).transpose(0, 2, 1, 3).reshape(k * l, -1)
    v = cut(g).var(1); e = ((cut(g) - cut(b)) ** 2).mean(1); strong = v > 100; r = e / (v + 50); return r, v, e, (H, W)
if __name__ == '__main__':
    for p in sys.argv[1:]:
        x = ppm(p) if p.endswith('ppm') else look.bmp(p); print(p.split('/')[-1], x.shape[:2])
        for n in (256, 400, 576, 784, 1024):
            r, v, e, size = measure(x, n)
            if np.isscalar(r): print(f'  {n}: whole {size}'); break
            s = v > 100; print(f'  {n}: {size[0] // 32}x{size[1] // 32} strong {s.mean():.2f}  lost of strong: 50% {np.median(r[s]) if s.any() else 0:.3f} 90% {np.quantile(r[s], .9) if s.any() else 0:.3f} 98% {np.quantile(r[s], .98) if s.any() else 0:.3f} | e>100 & r>.2: {((e > 100) & (r > .2)).mean():.4f}  e>200 & r>.3 {((e > 200) & (r > .3)).mean():.4f}')
