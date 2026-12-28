"""run.py TAG SIGMA [name=value ..]: rounds the experts of all layers and lets the lighter model read the test texts. What counts is how far its shares of all words are from those
of the original where the model has written. attn: SIGMA for the matrices of the attention, 0: they stay exact. experts=0: these stay exact. MORE: a folder with further texts to learn from. limit: experts that need more bits than this stay exact (4.125 bits). guard: experts stay exact if they do more harm in
the test texts than that for every bit that they save. save=1: the numbers go to WORK/out/TAG"""
from dense import *
tag, sg = sys.argv[1], float(sys.argv[2]); more = dict(limit=3.25, save=0, attn=0, experts=1, first=0, judge=1, guard=0); words = [w for w in sys.argv[3:]]
for w in words[:]:
    k, v = w.split('=')
    if k in more: more[k] = float(v); words.remove(w)
o = options(words); R = Rows(); wide = Rows(os.environ['MORE']) if 'MORE' in os.environ else R; f = Files(); seen = dict(np.load(HERE + '/inputs.npz')); looks = 0; out = WORK + f'/out/{tag}'; os.makedirs(out, exist_ok=True); inside = np.flatnonzero(R.test); lens = np.diff(R.first)[::8]; T = Texts(lens); emb = f.raw('model.embed_tokens.weight'); x = emb[torch.from_numpy(R.ids[inside].astype('i8'))].float().to(dev); del emb; want = torch.from_numpy(np.load(WORK + '/end.npy', mmap_mode='r')[inside]); say = torch.from_numpy(R.say[inside])
total, exact, every, worse = 0, 0, [], 0; log(len(inside), 'rows to test with,', int(say.sum()), 'words of the model')
def divergence(x): k = Last(f).compare(want[say].to(dev), x[say.to(dev)]); return k
EARLY = {0: .78, 1: .85, 2: .9, 3: .95}  # the first layers get words that no text to learn from has: their real harm is further from the calculated one
for l in range(L):
    a = Layer(f, l); res = []; saved = {}; mine = 0; b = Bench(a, wide) if more['experts'] and l >= more['first'] else None
    for i in range(0, E if b else 0, o['batch']):
        for y in b.light(list(range(i, min(E, i + o['batch']))), sg * EARLY.get(l, 1), o, more['limit']):
            if 'skip' in y: exact += 1; mine += 12.95e6; continue
            y |= b.judge(y) if more['judge'] else dict(row=0., text=0., start=0., rel=0.); y['bytes'] = size(y['ka']) + size(y['kb']); z = bits(y)[2]; bad = more['guard'] and (max(y['row'], 0) * max(y['text'], 0))**.5 > more['guard'] * (4.17 - z); worse += bad; heavy = z > more['limit'] or bad; y['exact'] = heavy; exact += heavy; mine += 12.95e6 if heavy else y['bytes'] + 24e3; res.append({k: y[k] for k in ('e', 'ka', 'kb', 'harm', 'use', 'row', 'text', 'start', 'rel', 'bytes', 'exact')})
            if not heavy:
                a.light[y['e']] = tuple(z.half() if z.dim() == 2 else z for z in (y['qa'].float() * y['ca'], y['ab'], y['qb'].float() * y['cb'], y['bb']))
                if more['save']: small = lambda q, k: ((q / (2 + (k >> 4)).repeat_interleave(4, 0).repeat_interleave(32, 1) - 1) / 2).round().to(torch.int8).cpu(); saved[y['e']] = dict(qa=small(y['qa'], y['ka']), qb=small(y['qb'], y['kb']), **{k: y[k].cpu() for k in ('ka', 'kb', 'ca', 'cb', 'ab', 'bb')})
            del y
    del b; torch.cuda.empty_cache()
    if more['attn']:
        d = Dense(a, R, seen).light(more['attn']); looks += sum(map(megabytes, d)); log(f'{l:2d} attention:', ', '.join(f'{z["bits"]:.2f} bits, harm {z["harm"]:.0f}, relative error {z["rel"]:.4f}' for z in d), f'{sum(map(megabytes, d)):.1f} MB')
        if more['save']: torch.save([{k: z[k].cpu() if torch.is_tensor(z[k]) else z[k] for k in z} for z in d], out + f'/{l}-looks.pt')
        del d; torch.cuda.empty_cache()
    x = forward(a, T, x, F16)[0]; total += mine; every += res; res and log(f'{l:2d}', summary(res), f'{mine / 1e6:.0f} MB, {E - sum(not r["exact"] for r in res)} exact')
    if more['save']: torch.save(saved, out + f'/{l}.pt')
    with open(out + '/experts.json', 'w') as g: json.dump([{k: (v if not torch.is_tensor(v) else None) for k, v in r.items()} for r in every], g)
if more['save']: np.save(out + '/end.npy', x.cpu().numpy())
k = divergence(x); log(f'{tag} [{sg} {" ".join(words)}]: {total / 1e9:.3f} GB and {looks:.0f} MB, {exact} experts exact ({worse} for their harm), {total * 8 / (3 * D * H * E * L):.3f} bits; harm {sum(r["harm"] for r in every if not r["exact"]):.0f} by the calculation, {sum(r["row"] + r["start"] for r in every if not r["exact"]):.0f} in the test; divergence {float(k[0].mean()):.5f} (median {float(k[0].median()):.5f}), same first word {float(k[1].mean()):.4f}')
i = 0; per = []
for n, t in zip(lens, range(0, len(R.first) - 1, 8)): m = int(R.say[R.first[t]:R.first[t + 1]].sum()); per.append(float(k[0, i:i + m].mean())); i += m
log('texts:', ' '.join(f'{v:.3f}' for v in per))
