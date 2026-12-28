"""grad.py TEXTS.npz [SAMPLES]: what every layer gets in the texts, and what a change of its result does to the words that the model writes. For every state behind which it
wrote a word, another word is drawn from its shares, and the logarithm of that share is followed back through all layers. WORK/x-L, WORK/g-L: rows in half precision, divided by
their size (.npy with the sizes beside them)"""
from oss import *
d = np.load(sys.argv[1]); many = int(sys.argv[2]) if len(sys.argv) > 2 else 1; ids, first, prompt = d['ids'], d['first'], d['prompt']; n = len(ids); lens = np.diff(first); f = Files(); PART = int(os.environ.get('PART', 45000)); say = np.zeros(n, bool)
for a, b, p in zip(first[:-1], first[1:], prompt): say[a + p - 1:b - 1] = True
cuts, at = [0], 0  # parts of whole texts
for i in range(len(lens)):
    if first[i + 1] - first[cuts[-1]] > PART: cuts.append(i)
cuts.append(len(lens)); parts = [(first[a], first[b], Texts(lens[a:b])) for a, b in zip(cuts, cuts[1:])]; log(n, 'rows,', int(say.sum()), 'words of the model,', len(lens), 'texts in', len(parts), 'parts'); np.savez(WORK + '/rows.npz', ids=ids, first=first, prompt=prompt, say=say)
def keep(name, shape): return np.lib.format.open_memmap(WORK + f'/{name}.npy', 'w+', 'f2', shape)
def store(out, sizes, lo, hi, x): r = x.square().mean(-1, keepdim=True).sqrt().clamp(min=1e-30); out[lo:hi] = (x / r).half().cpu().numpy(); sizes[lo:hi] = r[:, 0].cpu().numpy()
def load(name, lo, hi, s=()): return torch.from_numpy(np.array(np.load(WORK + f'/{name}.npy', mmap_mode='r')[(*s, slice(lo, hi))])).to(dev).float() * torch.from_numpy(np.load(WORK + f'/{name}-size.npy')[(*s, slice(lo, hi))]).to(dev).float()[:, None]
emb = f.raw('model.embed_tokens.weight'); x = [emb[torch.from_numpy(ids[a:b].astype('i8'))].float() for a, b, _ in parts]; del emb
again = 'AGAIN' in os.environ  # the way forward is there already
for l in range(0 if not again else L, L):
    a = Layer(f, l); out, sizes = keep(f'x-{l}', (n, D)), np.empty(n, 'f')
    for i, (lo, hi, t) in enumerate(parts): y = x[i].to(dev); store(out, sizes, lo, hi, y); x[i] = forward(a, t, y, F16)[0].cpu()
    np.save(WORK + f'/x-{l}-size.npy', sizes); del out; log('forward', l, f'{free():.1f} GB free')
if again: end = np.load(WORK + '/end.npy'); x = [torch.from_numpy(end[a:b]) for a, b, _ in parts]
last = Last(f); G = []; surprise = 0
for i, (lo, hi, t) in enumerate(parts): y = x[i].to(dev); g = last.start(y, many, seed=i) * torch.from_numpy(say[lo:hi]).to(dev)[None, :, None]; G.append(g.cpu())
if not again: np.save(WORK + '/end.npy', torch.cat(x).numpy())
del last, x
for l in reversed(range(L)):
    a = Layer(f, l); out, sizes = keep(f'g-{l}', (many, n, D)), np.empty((many, n), 'f')
    for i, (lo, hi, t) in enumerate(parts):
        g = G[i].to(dev)
        for s in range(many): store(out[s], sizes[s], lo, hi, g[s])
        G[i] = backward(a, t, load(f'x-{l}', lo, hi), g, F16).cpu()
    np.save(WORK + f'/g-{l}-size.npy', sizes); del out; log('backward', l, f'size of the changes {np.sqrt((sizes[:, say]**2).mean()):.3g}, first word {np.sqrt((sizes[:, first[:-1]]**2).mean()):.3g}')
