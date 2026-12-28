"""same.py [REGEX] [LAYERS]: compares tensors of the fine-tuned and the original model completely, in pieces of 32 MB that are read at the same time. For stacked experts: which of the 256 differ, and by how much"""
import concurrent.futures, re, sys, time
import numpy as np, torch
from delta import Far, get, url
start = time.time(); want = sys.argv[1] if len(sys.argv) > 1 else r'mlp\.experts'; layers = [int(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2 else range(40); far = Far(0), Far(1); STEP = 1 << 25
def numbers(b): return torch.from_numpy(np.frombuffer(b, '<i2').copy()).view(torch.bfloat16).cuda().float()
def places(m, k): f = far[m].map[k]; at, h = far[m].head(f); a, b = h[k]['data_offsets']; return f, at + a, b - a, h[k]
with concurrent.futures.ThreadPoolExecutor(12) as pool:
    for l in layers:
        for k in sorted(k for k in far[0].map if f'language_model.layers.{l}.' in k and re.search(want, k)):
            (f, a, n, t), (g, b, n2, t2) = places(0, k), places(1, k); assert t['shape'] == t2['shape'] and n == n2 and t['dtype'] == 'BF16', (k, t, t2); count = t['shape'][0]; one = n // count; differ, change, size = torch.zeros(count).double(), torch.zeros(count).double(), torch.zeros(count).double()
            def part(i): e = min(i + STEP // one * one if one <= STEP else i + STEP, n); return i, get(url(0, f), a + i, a + e), get(url(1, g), b + i, b + e)
            step = STEP // one * one if one <= STEP else STEP
            for i, x, y in pool.map(part, range(0, n, step)):
                x, y = numbers(x), numbers(y); at = (torch.arange(len(x), device='cuda') * 2 + i) // one
                for s, v in ((differ, (x != y).float()), (change, (x - y).square()), (size, y.square())): s += torch.zeros(count, device='cuda').double().index_add_(0, at, v.double()).cpu()
            many = int((differ > 0).sum()); print(f'{time.time() - start:5.0f} s {k.split("language_model.")[1]:50s} {many} of {count} rows differ', '' if not many else f'numbers that differ {differ.sum() / (n / 2):.4f}, size of the change {(change.sum() / size.sum())**.5:.5f}; largest {[(int(e), round(float((change[e] / size[e])**.5), 5)) for e in change.div(size).argsort(descending=True)[:6]]}', flush=True)
