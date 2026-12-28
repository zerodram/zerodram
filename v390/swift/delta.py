"""delta.py FOLDER LAYERS|all [save]: what a fine-tuned model has changed against the one it was made of. Only the matrices of the attention are read, with range requests, as nothing
else differs (see diff.py). Prints the singular values of the changes against those of the rounding of the published numbers (bfloat16). save: keeps both matrices"""
import concurrent.futures, json, os, re, struct, sys, time, urllib.request
import numpy as np, torch
NAMES = os.environ.get('TUNED', 'ukisai/Swift-Qwen4-35B-A3B'), os.environ.get('BASE', 'Qwen/Qwen4-35B-A3B'); start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True)
def get(url, a=None, b=None):
    for i in range(5):
        try:
            r = urllib.request.Request(url, headers={'User-Agent': 'LocalAssistant/1.0'} | ({'Range': f'bytes={a}-{b - 1}'} if b else {}))
            with urllib.request.urlopen(r, timeout=120) as f: return f.read()
        except Exception as e: last = e; time.sleep(2)
    raise last
url = lambda m, f: f'https://huggingface.co/{NAMES[m]}/resolve/main/{f}'
class Far:
    """The tensors of a published model without its files"""
    def __init__(self, m): self.m = m; self.map = json.loads(get(url(m, 'model.safetensors.index.json')))['weight_map']; self.heads = {}
    def head(self, f):
        if f not in self.heads: n, = struct.unpack('<Q', get(url(self.m, f), 0, 8)); self.heads[f] = 8 + n, json.loads(get(url(self.m, f), 8, 8 + n))
        return self.heads[f]
    def raw(self, k):
        f = self.map[k]; at, h = self.head(f); a, b = h[k]['data_offsets']; cut = list(range(a, b, 1 << 25)) + [b]
        out = np.empty(b - a, 'u1')
        def part(i): out[cut[i] - a:cut[i + 1] - a] = np.frombuffer(get(url(self.m, f), at + cut[i], at + cut[i + 1]), 'u1')
        with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('LINES', 6))) as pool: list(pool.map(part, range(len(cut) - 1)))
        return torch.from_numpy(out).view(dict(BF16=torch.bfloat16, F32=torch.float32, F16=torch.float16, I64=torch.int64)[h[k]['dtype']]).view(h[k]['shape'])
def parts(names, l): return [k for k in names if re.search(rf'language_model\.layers\.{l}\.(self_attn\.[qkvo]_proj|linear_attn\.(in_proj_qkv|in_proj_z|out_proj))\.weight$', k)]
if __name__ == '__main__':
    folder = sys.argv[1]; os.makedirs(folder, exist_ok=True); new, old = Far(0), Far(1); layers = range(40) if sys.argv[2] == 'all' else map(int, sys.argv[2].split(',')); torch.set_num_threads(int(os.environ.get('THREADS', 1))); dev = os.environ.get('DEVICE', 'cpu')
    for l in layers:
        for k in parts(new.map, l):
            a, b = new.raw(k), old.raw(k)
            if len(sys.argv) > 3: torch.save((a, b), f'{folder}/{l}-{k.split(".")[-2]}.pt')
            x, y = a.to(dev).float(), b.to(dev).float(); d = x - y; step = torch.exp2(torch.floor(torch.log2(y.abs().clamp(min=1e-30))) - 7); noise = (step**2 / 12).sum().item() * 2  # both are rounded
            g = d @ d.T if d.shape[0] <= d.shape[1] else d.T @ d; s = torch.linalg.eigvalsh(g.double()).flip(0).clamp(min=0); all_ = s.sum().item(); m, n = max(d.shape), min(d.shape); edge = noise / (m * n) * (m**.5 + n**.5)**2
            many = int((s > 1.1 * edge).sum()); log(f'{l:2d} {k.split(".")[-2]:12s} {tuple(d.shape)} change {(all_ / (y**2).sum().item())**.5:.5f}, of which the rounding {(noise / (y**2).sum().item())**.5:.5f}; same {(d == 0).float().mean():.3f}; values above the noise {many} with {s[:many].sum().item() / all_:.3f} of the change; first', ' '.join(f'{v:.4f}' for v in s[:12].sqrt().tolist()), f'edge {edge**.5:.4f}, at 16 32 64 128:', ' '.join(f'{v:.4f}' for v in s[[15, 31, 63, 127]].sqrt().tolist()))
