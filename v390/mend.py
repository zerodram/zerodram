"""mend.py TAG [WAY]: the numbers with which patch.py makes up for the shrinking that fix.py has found: for every lighter expert the factor of its results and their means before and after rounding, from three quarters
of the texts to learn from. Then reads the test texts with them. router=1: also fits the scores of the experts again, to the states that the lighter model really has"""
from dense import *
tag = sys.argv[1]; opt = dict(w.split('=') for w in sys.argv[2:]); power = float(opt.get('power', 1)); router = int(opt.get('router', 0)); R = Rows(); f = Files(); seen = dict(np.load(HERE + '/inputs.npz')); path = f'{WORK}/out/{tag}'
learn = [int(x) for x in opt.get('learn', '1,3,5,7').split(',')]; pick = np.flatnonzero(np.isin(R.text % 8, learn + [0]) & (R.text < len(R.first) - 1)); test = torch.from_numpy(R.test[pick]).to(dev); T = Texts(np.diff(R.first)[np.unique(R.text[pick])]); ok = torch.from_numpy((R.place[pick] >= START) & ~R.test[pick]).to(dev); say = torch.from_numpy(R.say[pick].astype(bool) & R.test[pick])
cuts = np.flatnonzero(np.diff(pick) > 1) + 1; RUNS = [(p[0], p[-1] + 1) for p in np.split(pick, cuts)]; x = f.raw('model.embed_tokens.weight')[torch.from_numpy(R.ids[pick].astype('i8'))].float().to(dev); X = {'light': x.clone(), 'mended': x.clone()} | ({'and the router': x.clone()} if router else {}); keep = {}; log(len(pick), 'rows,', int(ok.sum()), 'to learn from')
def full(q, k, c): k = k.to(dev); t = torch.where(k & 15 > 0, 2 + (k >> 4), torch.zeros_like(k)).float().repeat_interleave(4, 0).repeat_interleave(32, 1); return (t * (2 * q.to(dev).float() + 1) * c.to(dev)).half()
def part(name, s=None):
    m = np.load(f'{WORK}/{name}.npy', mmap_mode='r'); m = m if s is None else m[s]; z = np.load(f'{WORK}/{name}-size.npy'); z = z if s is None else z[s]; return torch.from_numpy(np.concatenate([m[a:b] for a, b in RUNS])).to(dev).float() * torch.from_numpy(np.concatenate([z[a:b] for a, b in RUNS])).to(dev).float()[:, None]
for l in range(L):
    a = Layer(f, l); d = torch.load(f'{path}/{l}.pt', map_location='cpu', weights_only=True); light = {e: (full(y['qa'], y['ka'], y['ca']), y['ab'].to(dev), full(y['qb'], y['kb'], y['cb']), y['bb'].to(dev)) for e, y in d.items()}; W0, b0 = dict(a.W), dict(a.b); W1, b1 = dict(a.W), dict(a.b)
    for i, z in enumerate(torch.load(f'{path}/{l}-looks.pt', map_location='cpu', weights_only=True)):
        V = z['q'].to(dev).float() * z['c'].to(dev) / 4; back = torch.empty_like(V); back[:, slice(None) if i else PLACE] = V; zero, by = torch.from_numpy(seen['ao'[i] + str(l)]).to(dev).float(); back /= by[:, None]
        for k, w in [('o', back)] if i else zip('qkv', back.split(SPLIT, 1)): b1[k] = b0[k] + zero @ (W0[k] - w); W1[k] = w.contiguous()
    y = part(f'x-{l}'); c = unit(y + T.attend(a, y)) * a.n2; del y; best, share, score = choose(a, c); rows = {}
    for e, (r, k) in enumerate(groups(best)):
        if e not in light: continue
        s = ok[r]; r, k = r[s][:12000], k[s][:12000]
        if len(r) < 8: rows[e] = (0, 0., 0., None, None); continue
        w = share[r, k][:, None]; Y, Z = ((hidden((c[r].half() @ A).float() + ab).half() @ B).float() + bb for A, ab, B, bb in (a.expert(e, F16), light[e])); m, mz = ((w * v).sum(0) / w.sum() for v in (Y, Z)); Y, Z = (Y - m) * w, (Z - mz) * w; rows[e] = (len(r), float((Y * Y).sum()), float((Y * Z).sum()), m, mz)
    n = np.array([v[:3] for v in rows.values()], float).reshape(-1, 3); mean = n[:, 1:].sum(0) / max(n[:, 0].sum(), 1); better = {}; few = 300.
    for e, (A, ab, B, bb) in light.items():
        v = rows[e]; q = (v[1] + few * mean[0]) / max(v[2] + few * mean[1], 1e-30); q = 1 + (q - 1) * power; m, mz = (v[3], v[4]) if v[3] is not None else (torch.zeros(D, device=dev),) * 2; better[e] = (A, ab, (B.float() * q).half(), q * (bb - mz) + m); keep |= {f'v{l}-{e}': np.float64(q), f'm{l}-{e}': m.cpu().numpy(), f'z{l}-{e}': mz.cpu().numpy()}
    a.W, a.b = W1, b1; r0, rb0 = a.r, a.rb
    for way in X:
        a.r, a.rb, a.light = r0, rb0, light if way == 'light' else better
        if way == 'and the router':  # scores as the original has them, from the states of the lighter model
            z = unit(X[way] + T.attend(a, X[way])) * a.n2; m, ms = z[ok].mean(0), score[ok].mean(0); G, C, few = torch.zeros(D, D, device=dev).double(), torch.zeros(D, E, device=dev).double(), int(ok.sum())
            for i in ok.nonzero()[:, 0].split(20000): u = z[i] - m; G += (u.T @ u).double(); C += (u.T @ (score[i] - ms - u @ r0)).double()
            G /= few; C /= few; G.diagonal().add_(float(opt.get('damp', .1)) * G.diagonal().mean()); a.r = r0 + torch.linalg.solve(G, C).float(); a.rb = ms - m @ a.r; keep |= {f'r{l}': a.r.cpu().numpy(), f'rb{l}': a.rb.cpu().numpy()}; p = [choose(a, z[test])[0]]; a.r, a.rb = r0, rb0; p.append(choose(a, z[test])[0]); a.r, a.rb = (torch.from_numpy(keep[f'{k}{l}']).to(dev) for k in ('r', 'rb'))
            log(f'{l:2d} other experts than the original {1 - (best[test][:, :, None] == p[1][:, None]).any(2).float().mean().item():.4f}, with the new scores {1 - (best[test][:, :, None] == p[0][:, None]).any(2).float().mean().item():.4f}'); del z, G, C
        X[way] = forward(a, T, X[way], F16)[0]
    log(f'{l:2d} {len(light)} lighter, factor {np.mean([keep[f"v{l}-{e}"] for e in light]) if light else 1:.4f}'); del a, light, better, d, c; torch.cuda.empty_cache()
np.savez(f'{path}/mend{opt.get("name", "")}.npz', **keep); last = Last(f); want = torch.from_numpy(np.load(WORK + '/end.npy', mmap_mode='r')[pick[say.numpy()]])
for way, y in X.items(): k = last.compare(want.to(dev).float(), y[say.to(dev)]); log(f'{way}: divergence {k[0].mean():.5f}, median {k[0].median():.5f}, above 1: {int((k[0] > 1).sum())}, same first word {k[1].mean():.4f}')
