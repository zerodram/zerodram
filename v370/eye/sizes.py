import os
import sys, time, look, numpy as np, zerodram as zd; from auto import ppm
P = os.environ['S'] + '/t/eye/'; m = zd.Model(P + '../pair/models/qwen4-35b.zdram', memory=4e9); m.eye(P + 'work/a3.eyes'); print('open')
for f in [P + f'pics/{n}.png' for n in 'shapes chart receipt molecule penguin violin fortune_cookie'.split()] + [P + f'work/big/{n}.png' for n in 'lesson log menu letter'.split()] + [P + f'photo/p{i}.ppm' for i in range(1, 12)]:
    x = ppm(f) if f.endswith('ppm') else look.bmp(f); t = time.time(); p = m.see(x); t = time.time() - t; print(f.split('/')[-1], x.shape[:2], f'{p.rows}x{p.columns} = {len(p.ids)}', 'fine' if p.fine else '', f'{t:.2f} s', flush=True)
