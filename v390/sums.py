"""sums.py TAG [LAYERS]: where the real harm comes from. The calculation adds up the squares of what every error does to the logarithms of the shares, row by row and layer by layer.
If errors go the same way in many layers, or in many rows of a text, their sum counts instead. Compares all of these in the test texts, with the states and choices of the original"""
from dense import *
tag = sys.argv[1]; layers = int(sys.argv[2]) if len(sys.argv) > 2 else L; R = Rows(); f = Files(); path = f'{WORK}/out/{tag}'; inside = np.flatnonzero(R.test); T = Texts(np.diff(R.first)[::8]); RUNS = [(a, b) for a, b in zip(R.first[:-1:8], R.first[1::8])]; words = int(R.say[inside].sum())
text = torch.from_numpy(np.repeat(np.arange(len(RUNS)), [b - a for a, b in RUNS])).to(dev); n = len(RUNS); per = torch.zeros(n, device=dev).index_add_(0, text, torch.from_numpy(R.say[inside]).to(dev).float())
def full(q, k, c): k = k.to(dev); t = torch.where(k & 15 > 0, 2 + (k >> 4), torch.zeros_like(k)).float().repeat_interleave(4, 0).repeat_interleave(32, 1); return (t * (2 * q.to(dev).float() + 1) * c.to(dev)).half()
def part(name, s=None):
    m = np.load(f'{WORK}/{name}.npy', mmap_mode='r'); m = m if s is None else m[s]; z = np.load(f'{WORK}/{name}-size.npy'); z = z if s is None else z[s]; return torch.from_numpy(np.concatenate([m[a:b] for a, b in RUNS])).to(dev).float() * torch.from_numpy(np.concatenate([z[a:b] for a, b in RUNS])).to(dev).float()[:, None]
total = torch.zeros(2, len(inside), device=dev); whole = torch.zeros(2, n, device=dev); alone = apart = 0.; scale = .5 / 2 / words; table = []
for l in range(layers):
    a = Layer(f, l); d = torch.load(f'{path}/{l}.pt', map_location='cpu', weights_only=True); light = {e: (full(y['qa'], y['ka'], y['ca']), y['ab'].to(dev), full(y['qb'], y['kb'], y['cb']), y['bb'].to(dev)) for e, y in d.items()}
    y = part(f'x-{l}'); c = unit(y + T.attend(a, y)) * a.n2; best, share, _ = choose(a, c); del y; Y = mix(a, c, best, share, F16); a.light = light; E_ = mix(a, c, best, share, F16) - Y; del Y, c
    p = torch.stack([(part(f'g-{l}', s) * E_).sum(1) for s in range(2)]); t = torch.zeros(2, n, device=dev).index_add_(1, text, p); total += p; whole += t; one, some = float(p.square().sum()) * scale, float(t.square().sum()) * scale; alone += one; apart += some; table.append(t.square().sum(0) * .25)
    m = torch.zeros(n, D, device=dev).index_add_(0, text, E_) / torch.bincount(text, minlength=n)[:, None]; log(f'{l:2d} by row {one:.5f}, summed over each text {some:.5f}; part of the error that is the same in the whole text {float((m.square().sum(1) * torch.bincount(text, minlength=n)).sum() / E_.square().sum()):.3f}'); del a, light, d, E_; torch.cuda.empty_cache()
log(f'all layers: every row and layer alone {alone:.5f}; layers together {float(total.square().sum()) * scale:.5f}; rows of a text together {apart:.5f}; both {float(whole.square().sum()) * scale:.5f}')
log('texts, both together:', ' '.join(f'{x:.3f}' for x in (whole.square().sum(0) * .25 / per).tolist())); log('texts, rows together: ', ' '.join(f'{x:.3f}' for x in (sum(table) / per).tolist()))
