"""wide.py LAYER TALKS.npz FOLDER: what arrives at a layer of the original model in many texts, for light.py (WIDE=FOLDER): inputs only, no gradients, so that ten times as many texts fit"""
from oss import *
stop, talks, out = int(sys.argv[1]), np.load(sys.argv[2]), sys.argv[3]; os.makedirs(out, exist_ok=True); f = Files(); ids, first = talks['ids'].astype('i8'), talks['first']; cuts = [0]
while cuts[-1] < len(first) - 1: cuts.append(max(cuts[-1] + 1, int(np.searchsorted(first, first[cuts[-1]] + 60000, side='right')) - 1))
emb = f.raw('model.embed_tokens.weight'); X = [small(emb[torch.from_numpy(ids[first[a]:first[b]])].float().to(dev)) for a, b in zip(cuts, cuts[1:])]; X = [(x.half().cpu(), r.half().cpu() if float(r.max()) < 6e4 else r.cpu()) for x, r in X]; T = [Texts(np.diff(first[a:b + 1])) for a, b in zip(cuts, cuts[1:])]; del emb; log(len(first) - 1, 'texts,', len(ids), 'words in', len(X), 'parts')
for l in range(stop):
    a = Layer(f, l)
    for i, (x, r) in enumerate(X): y = forward(a, T[i], x.to(dev).float() * r.to(dev).float(), F16)[0]; x, r = small(y); X[i] = x.half().cpu(), r.cpu(); del x, r, y
    del a; torch.cuda.empty_cache(); log(l, f'{torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
np.save(f'{out}/x-{stop}.npy', torch.cat([x for x, _ in X]).numpy()); np.save(f'{out}/x-{stop}-size.npy', torch.cat([r[:, 0].float() for _, r in X]).numpy()); np.savez(out + '/rows.npz', ids=ids, first=first, prompt=talks['prompt']); log('done')
