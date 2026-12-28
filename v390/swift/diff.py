"""How far the weights of two published models are from each other: small pieces of some tensors, read with range requests"""
import concurrent.futures, json, struct, sys, urllib.request
import numpy as np
P = sys.argv[1]; NAMES = 'ukisai/Swift-Qwen4-35B-A3B', 'Qwen/Qwen4-35B-A3B'
def get(url, a, b):
    for i in range(4):
        try:
            r = urllib.request.Request(url, headers={'Range': f'bytes={a}-{b - 1}', 'User-Agent': 'LocalAssistant/1.0'})
            with urllib.request.urlopen(r, timeout=30) as f: return f.read(b - a)
        except Exception as e: last = e
    raise last
maps = [json.load(open(f'{P}/{n.replace("/", "_")}-index.json'))['weight_map'] for n in NAMES]
url = lambda m, f: f'https://huggingface.co/{NAMES[m]}/resolve/main/{f}'
import re
want = [k for k in maps[0] if re.search(r'layers\.(0|1|3|20|22|39)\.', k) or 'layers' not in k or 'mtp' in k]
if len(sys.argv) > 2: want = [k for k in maps[0] if re.search(sys.argv[2], k)]
want = [k for k in want if not re.search(r'shard_(?!0\.|64\.|127\.)', k)]
if len(want) > 330: want = want[::len(want) // 330 + 1]
heads = {}
def head(job):
    m, f = job; n, = struct.unpack('<Q', get(url(m, f), 0, 8)); h = json.loads(get(url(m, f), 8, 8 + n)); return job, (8 + n, h)
with concurrent.futures.ThreadPoolExecutor(8) as pool:
    heads = dict(pool.map(head, {(m, maps[m][k]) for m in (0, 1) for k in want}))
    def piece(m, k):
        at, h = heads[m, maps[m][k]]; t = h[k]; a, b = t['data_offsets']; n = min(b - a, 1 << 14); lo = (b - a - n) // 2 // 4 * 4; raw = get(url(m, maps[m][k]), at + a + lo, at + a + lo + n)
        if t['dtype'] == 'BF16': return (np.frombuffer(raw, '<u2').astype('u4') << 16).view('f4'), t
        return np.frombuffer(raw, {'F32': '<f4', 'F16': '<f2', 'I64': '<i8'}[t['dtype']]).astype('f'), t
    def one(k): (x, t), (y, _) = piece(0, k), piece(1, k); return k, t['shape'], float(np.sqrt(((x - y)**2).sum() / max((y**2).sum(), 1e-30))), float((x == y).mean())
    out = list(pool.map(one, want))
groups = {}
for k, shape, far, same in out:
    g = re.sub(r'\d+', '#', k); groups.setdefault(g, []).append((far, same, shape, k))
for g, v in sorted(groups.items(), key=lambda z: -max(x[0] for x in z[1])): print(f'{max(x[0] for x in v):8.5f} {np.mean([x[0] for x in v]):8.5f} same {np.mean([x[1] for x in v]):.3f} {len(v):3d} {v[0][2]} {g}')
