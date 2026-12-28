import os
from auto import *
P = os.environ['S'] + '/t/eye/'; SIZE = dict(lesson=15, log=13, menu=17, letter=14)
for k, s in SIZE.items():
    x = look.bmp(P + f'work/big/{k}.png'); h, w = x.shape[:2]; print(k, x.shape[:2], 'font', 3 * s)
    for want in (18, 15, 13, 12, 11, 10, 9, 8, 7):
        n = round(h * w * (want / (3 * s)) ** 2 / 1024)
        g = x.astype(float) @ [.299, .587, .114]; H, W = vit.sides(h, w, least=1024, most=n * 1024); b = res(np.clip(np.rint(res(g, H, W)), 0, 255), h, w); B = 32; K, L = h // B, w // B; cut = lambda a: a[:K * B, :L * B].reshape(K, B, L, B).transpose(0, 2, 1, 3).reshape(K * L, -1)
        v = cut(g).var(1); e = ((cut(g) - cut(b)) ** 2).mean(1); m = v > 100; r = e / (v + 50); print(f'  font {3 * s * math.sqrt(H * W / (h * w)):.1f} px, {H // 32}x{W // 32} = {H * W // 1024}: strong {m.mean():.2f} lost 50% {np.median(r[m]):.3f} 90% {np.quantile(r[m], .9):.3f} | e>100&r>.2 {((e > 100) & (r > .2)).mean():.3f}  e>200&r>.3 {((e > 200) & (r > .3)).mean():.3f}')
