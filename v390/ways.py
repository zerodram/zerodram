"""ways.py TAG: reads the test texts with the lighter model in several ways, to see what the difference to the original comes from: does it take other experts, and what if it did not?
The experts of the original come from its states. Also counts how often the choice differs"""
from dense import *
tag = sys.argv[1]; R = Rows(); f = Files(); path = f'{WORK}/out/{tag}'; inside = np.flatnonzero(R.test); T = Texts(np.diff(R.first)[::8]); RUNS = [(a, b) for a, b in zip(R.first[:-1:8], R.first[1::8])]; want = torch.from_numpy(np.load(WORK + '/end.npy', mmap_mode='r')[inside]); say = torch.from_numpy(R.say[inside].astype(bool))
WAYS = ['as it is', 'the experts of the original', 'only its shares', 'its experts and shares', 'the other experts exact', 'exact, experts of the light one']; x = f.raw('model.embed_tokens.weight')[torch.from_numpy(R.ids[inside].astype('i8'))].float().to(dev); X = [x.clone() for _ in WAYS]; swaps = np.zeros((L, 3))
def full(q, k, c): k = k.to(dev); t = torch.where(k & 15 > 0, 2 + (k >> 4), torch.zeros_like(k)).float().repeat_interleave(4, 0).repeat_interleave(32, 1); return (t * (2 * q.to(dev).float() + 1) * c.to(dev)).half()
def states(name): m, z = np.load(f'{WORK}/{name}.npy', mmap_mode='r'), np.load(f'{WORK}/{name}-size.npy'); return torch.from_numpy(np.concatenate([m[a:b] for a, b in RUNS])).to(dev).float() * torch.from_numpy(np.concatenate([z[a:b] for a, b in RUNS])).to(dev).float()[:, None]
def step(a, x, best=None, share=None):
    x = x + T.attend(a, x); c = unit(x) * a.n2; s = c @ a.r + a.rb; mine = s.topk(TOP, 1).indices; best = mine if best is None else best; share = s.gather(1, best).softmax(1) if share is None else share; return x + mix(a, c, best, share, F16), mine
for l in range(L):
    a = Layer(f, l); d = torch.load(f'{path}/{l}.pt', map_location='cpu', weights_only=True); light = {e: (full(y['qa'], y['ka'], y['ca']), y['ab'].to(dev), full(y['qb'], y['kb'], y['cb']), y['bb'].to(dev)) for e, y in d.items()}; W0, b0 = dict(a.W), dict(a.b); W1, b1 = dict(a.W), dict(a.b); y = states(f'x-{l}'); c = unit(y + T.attend(a, y)) * a.n2; best, share, _ = choose(a, c); del y, c
    for i, z in enumerate(torch.load(f'{path}/{l}-looks.pt', map_location='cpu', weights_only=True)):
        V = z['q'].to(dev).float() * z['c'].to(dev) / 4; back = torch.empty_like(V); back[:, slice(None) if i else PLACE] = V; zero, by = torch.from_numpy(seen[('a', 'o')[i] + str(l)]).to(dev).float() if 'seen' in globals() else torch.from_numpy(np.load(HERE + '/inputs.npz')[('a', 'o')[i] + str(l)]).to(dev).float(); back /= by[:, None]
        for k, w in [('o', back)] if i else zip('qkv', back.split(SPLIT, 1)): b1[k] = b0[k] + zero @ (W0[k] - w); W1[k] = w.contiguous()
    a.W, a.b, a.light = W1, b1, light; X[0], mine = step(a, X[0]); X[1], other = step(a, X[1], best); X[2], _ = step(a, X[2], None, None) if l % 1 else (X[2], None); X[3], _ = step(a, X[3], best, share)
    same = lambda p: (best[:, :, None] == p[:, None]).any(2).float().mean().item(); swaps[l] = 1 - same(mine), 1 - same(other), 0
    # exact weights, but the experts that the lighter model takes
    a.W, a.b, a.light = W0, b0, {}; X[5], _ = step(a, X[5], mine); X[4], _ = step(a, X[4]); log(f'{l:2d} other experts: {swaps[l, 0]:.4f}, with the choice of the original before {swaps[l, 1]:.4f}'); del a, light, d; torch.cuda.empty_cache()
last = Last(f)
for i in (0, 1, 3, 4, 5): k = last.compare(want[say].to(dev).float(), X[i][say.to(dev)]); log(f'{WAYS[i] if i != 4 else "the original again"}: divergence {k[0].mean():.5f}, median {k[0].median():.5f}, above 1: {int((k[0] > 1).sum())}, same first word {k[1].mean():.4f}')
