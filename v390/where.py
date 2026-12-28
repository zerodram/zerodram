"""where.py TAG [MANY]: the words of the test texts at which the lighter model of run.py is furthest from the original, and what part of the whole they are"""
from light import *
from tokenizers import Tokenizer
tag = sys.argv[1]; many = int(sys.argv[2]) if len(sys.argv) > 2 else 30; R = Rows(); last = Last(Files()); a = np.load(WORK + '/end.npy', mmap_mode='r'); b = np.load(f'{WORK}/out/{tag}/end.npy', mmap_mode='r')
inside = np.flatnonzero(R.test); say = R.say[inside].astype(bool); rows = inside[say]; mine = np.flatnonzero(say); t = lambda x: torch.from_numpy(np.array(x)).to(dev).float(); tok = Tokenizer.from_file(os.environ.get('MODEL', '/content/m') + '/tokenizer.json')
k = []; top = []; sure = []
for i in range(0, len(rows), 500):
    p, q = (last.scores(t(x)).log_softmax(1) for x in (a[rows[i:i + 500]], b[mine[i:i + 500]])); k.append((p.exp() * (p - q)).sum(1)); u, v = p.argmax(1), q.argmax(1); g = torch.arange(len(p), device=dev); top.append(torch.stack([u, v], 1)); sure.append(torch.stack([p[g, u], q[g, u], p[g, v], q[g, v]], 1).exp())
k, top, sure = (torch.cat(x).cpu().numpy() for x in (k, top, sure)); order = np.argsort(-k); total = k.sum(); text = R.text[rows]; start = np.array([rows[text == x].min() for x in np.unique(text)]); since = rows - start[np.searchsorted(np.unique(text), text)]
print(f'{len(k)} words, mean {k.mean():.4f}, median {np.median(k):.4f}, same first {(top[:, 0] == top[:, 1]).mean():.4f}'); print('part of the sum in the words above:', ', '.join(f'{x}: {k[k > x].sum() / total:.2f} ({(k > x).sum()})' for x in (3, 1, .3, .1, .03, .01)))
print('by how sure the original is:', ', '.join(f'{lo:g}-{hi:g}: {k[s].mean():.4f} of {s.sum()}' for lo, hi in ((0, .3), (.3, .6), (.6, .9), (.9, .99), (.99, .999), (.999, 1.1)) if (s := (sure[:, 0] >= lo) & (sure[:, 0] < hi)).sum())); print('by words since the beginning:', ', '.join(f'{lo}-{hi}: {k[s].mean():.4f} of {s.sum()}' for lo, hi in ((0, 5), (5, 20), (20, 100), (100, 300), (300, 1000), (1000, 9999)) if (s := (since >= lo) & (since < hi)).sum()))
say_ = lambda i: repr(tok.decode([int(i)], skip_special_tokens=False))
for i in order[:many]: r = rows[i]; print(f'{k[i]:5.2f} text {text[i]} word {since[i]}: {say_(top[i, 0])} {sure[i, 0]:.2f} -> {sure[i, 1]:.3f}, {say_(top[i, 1])} {sure[i, 2]:.3f} -> {sure[i, 3]:.2f}; after', repr(tok.decode(R.ids[max(r - 11, R.first[text[i]]):r + 1].tolist(), skip_special_tokens=False))[:90])
np.savez(f'{WORK}/out/{tag}/where.npz', k=k, rows=rows, top=top, sure=sure)
