"""fix.py TAG [LAYERS]: rounding to the nearest numbers makes weights smaller on average, so the results of all lighter experts shrink a little, always in the same direction. That adds
up over the layers. Measures by how much (in texts to learn from), and reads the test texts with several ways to make up for it. Saves the factors in WORK/out/TAG/factor.json"""
from dense import *
tag = sys.argv[1]; layers = int(sys.argv[2]) if len(sys.argv) > 2 else L; R = Rows(); f = Files(); seen = dict(np.load(HERE + '/inputs.npz')); inside = np.flatnonzero(R.test); T = Texts(np.diff(R.first)[::8]); path = f'{WORK}/out/{tag}'
pick = np.flatnonzero(np.isin(R.text % 8, (1, 5)) & (R.text < len(R.first) - 1)); T2 = Texts(np.diff(R.first)[np.unique(R.text[pick])]); ok = torch.from_numpy(R.place[pick] >= START).to(dev); want = torch.from_numpy(np.load(WORK + '/end.npy', mmap_mode='r')[inside]); say = torch.from_numpy(R.say[inside].astype(bool))
WAYS = ['as it is', 'half', 'whole', '1.5 times', 'by the change of the words', 'exact experts', 'exact attention']; x = f.raw('model.embed_tokens.weight')[torch.from_numpy(R.ids[inside].astype('i8'))].float().to(dev); X = [x.clone() for _ in WAYS]; found = []; saved = []
def full(q, k, c): k = k.to(dev); t = torch.where(k & 15 > 0, 2 + (k >> 4), torch.zeros_like(k)).float().repeat_interleave(4, 0).repeat_interleave(32, 1); return (t * (2 * q.to(dev).float() + 1) * c.to(dev)).half()
def part(name, s=None):
    m = np.load(f'{WORK}/{name}.npy', mmap_mode='r'); m = m if s is None else m[s]; z = np.load(f'{WORK}/{name}-size.npy'); z = z if s is None else z[s]; return torch.from_numpy(np.concatenate([m[a:b] for a, b in RUNS])).to(dev).float() * torch.from_numpy(np.concatenate([z[a:b] for a, b in RUNS])).to(dev).float()[:, None]
cuts = np.flatnonzero(np.diff(pick) > 1) + 1; RUNS = [(p[0], p[-1] + 1) for p in np.split(pick, cuts)]
for l in range(layers):
    a = Layer(f, l); d = torch.load(f'{path}/{l}.pt', map_location='cpu', weights_only=True); light = {e: (full(y['qa'], y['ka'], y['ca']), y['ab'].to(dev), full(y['qb'], y['kb'], y['cb']), y['bb'].to(dev)) for e, y in d.items()}; W0, b0 = dict(a.W), dict(a.b); W1, b1 = dict(a.W), dict(a.b)
    for i, z in enumerate(torch.load(f'{path}/{l}-looks.pt', map_location='cpu', weights_only=True) if os.path.exists(f'{path}/{l}-looks.pt') else []):
        V = z['q'].to(dev).float() * z['c'].to(dev) / 4; back = torch.empty_like(V); back[:, slice(None) if i else PLACE] = V; zero, by = (torch.from_numpy(seen[f'{k}{l}'][i]).to(dev).float() for k in 'ao'); back /= by[:, None]
        for k, w in [('o', back)] if i else zip('qkv', back.split(SPLIT, 1)): b1[k] = b0[k] + zero @ (W0[k] - w); W1[k] = w.contiguous()
    y = part(f'x-{l}'); c = unit(y + T2.attend(a, y)) * a.n2; best, share, _ = choose(a, c); del y; G = [part(f'g-{l}', s) for s in range(2)]; rows = {}
    for e, (r, k) in enumerate(groups(best)):
        if e not in light: continue
        s = ok[r]; r, k = r[s][:6000], k[s][:6000]
        if len(r) < 8: rows[e] = (0, 0., 0., 0., 0., None, None); continue
        w = share[r, k][:, None]; Y, Z = ((hidden((c[r].half() @ A).float() + ab).half() @ B).float() + bb for A, ab, B, bb in (a.expert(e, F16), light[e])); m, mz = ((w * v).sum(0) / w.sum() for v in (Y, Z)); Y, Z = (Y - m) * w, (Z - mz) * w; p, q = (torch.stack([(g[r] * v).sum(1) for g in G]) for v in (Y, Z))
        rows[e] = (len(r), *(float(v) for v in ((Y * Y).sum(), (Y * Z).sum(), (p * p).sum(), (p * q).sum(), ((p - q)**2).sum())), m, mz)
    del G; n = np.array([v[:5] for v in rows.values()], float).reshape(-1, 5); mean = n[:, 1:].sum(0) / max(n[:, 0].sum(), 1); factor, sums = {}, []
    for e, v in rows.items(): few = 300.; u = [(v[i] + few * mean[i - 1]) for i in range(1, 5)]; factor[e] = (u[0] / u[1] if u[1] > 0 else 1., mean[2] / mean[3] if mean[3] > 0 else 1.)
    log(f'{l:2d} {len(light)} lighter; factor by size {mean[0] / mean[1] if len(n) else 1:.4f}, by the change of the words {mean[2] / mean[3] if len(n) else 1:.4f}; experts', ' '.join(f'{factor[e][0]:.3f}' for e in list(factor)[:12])); saved.append({int(e): factor[e] for e in factor})
    def times(z):
        out = {}
        for e, (A, ab, B, bb) in light.items():
            v, s = z(factor[e]), rows[e]; out[e] = (A, ab, B * v, bb * v) if s[-1] is None else (A, ab, (B.float() * v).half(), v * (bb - s[-1]) + s[-1])
        return out
    for i, way in enumerate(WAYS):
        a.W, a.b = (W0, b0) if way == 'exact attention' else (W1, b1); a.light = {} if way == 'exact experts' else light if i in (0, 6) else times((lambda z: 1 + (z[0] - 1) / 2, lambda z: z[0], lambda z: 1 + (z[0] - 1) * 1.5, lambda z: z[1])[i - 1]); X[i] = forward(a, T, X[i], F16)[0]
    del a, light, d, c; torch.cuda.empty_cache(); json.dump(saved, open(path + '/factor.json', 'w'))
if layers == L:
    last = Last(f)
    for way, y in zip(WAYS, X): k = last.compare(want[say].to(dev).float(), y[say.to(dev)]); log(f'{way}: divergence {k[0].mean():.5f}, median {k[0].median():.5f}, above 1: {int((k[0] > 1).sum())}, same first word {k[1].mean():.4f}')
