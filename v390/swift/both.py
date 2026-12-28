"""both.py OUT.npz [name=value ..]: far.py with more texts, and the rounding of the table of n-grams (../qwen/table.py) in the same run, since both read all weights of the original from the network.
The first half of the answers of Qwen4 chooses the directions of the thin matrices, the second half and texts in many languages are the test"""
import concurrent.futures, copy, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('LARGE', '/content/z/large'), HERE, HERE + '/../qwen']; ARGS, sys.argv = sys.argv, sys.argv[:1]
import numpy as np, torch
import qwen4 as Q, far as F, table as W
from bayes import bayes
from delta import Far
dev, B, P = Q.dev, Q.B, Q.P; o = dict(rank=64, joint=64, thin=32, learn=12, texts=12, other=8, length=1024, layers=40, rounds=25, rows=1 << 15, laps=16); o |= {k: int(v) for k, v in (w.split('=') for w in ARGS[2:])}; start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); torch.set_grad_enabled(False)
BOOKS = {'table with 1.5 bits, as today': (3, 2, 10), 'table with 2 bits': (4, 2, 11), 'table with 2.5 bits': (5, 2, 12), 'table with 3 bits': (3, 1, 10)}
def tables(g, ids):
    """What the table says to every token, first as published, then with every kind of rounding: [tokens, 2048]"""
    total = g.first[-1] + g.prime[-1]; rows = g.rows(ids); heads = rows.shape[-1]; flat = torch.as_tensor(rows).flatten(); some = torch.from_numpy(np.random.default_rng(0).integers(0, total, o['rows'])); size = torch.cat([torch.arange(a, a + 512) for a in g.first]); got = g.fetch(torch.cat([flat, some, size])); log(len(flat), 'rows of the table')
    scale = got[len(flat) + len(some):].float().view(len(g.first), -1).square().mean(1).sqrt().clamp(min=1e-9); e = got[:len(flat)]; x = (got[len(flat):len(flat) + len(some)].float() / scale[torch.bucketize(some, torch.tensor(g.first), right=True) - 1][:, None]).to(dev); unit = scale[torch.arange(len(flat)) % heads][:, None]
    _, same = flat.unique(return_inverse=True); at = torch.empty(int(same.max()) + 1, dtype=torch.long).scatter_(0, same, torch.arange(len(flat))); out = [e.view(-1, heads * Q.UNIT)]; log('kurtosis of a number', (x**4).mean().item() / x.square().mean().item()**2, 'spread of the sizes of rows', x.square().mean(1).sqrt().std().item())
    for name, way in BOOKS.items():
        c, error = W.learn(W.code(*way), x, o['laps']); z, wrong, all_ = torch.empty(len(at), Q.UNIT, dtype=torch.bfloat16), 0., 0.
        for s in torch.arange(len(at)).split(1 << 22 - way[2]): y = (e[at[s]].float() / unit[at[s]]).to(dev); v = c.book[c.search(y)].flatten(1); wrong += (v - y).square().sum().item(); all_ += y.square().sum().item(); z[s] = (v.cpu() * unit[at[s]]).bfloat16()
        out.append(z[same].view(-1, heads * Q.UNIT)); log(name, f'error of the book {error:.4f}, in the texts {wrong / all_:.4f}, {total * 128 * way[0] / way[1] / 8e9:.2f} GB'); torch.cuda.empty_cache()
    return out
def main():
    files = F.Net_Files(Far(1)); T = o['length']; ids, first = F.talks(os.environ.get('TEXTS', f'/content/w/qwen-{o["learn"] + o["texts"]}x{T}.npz'), o['learn'] + o['texts'], T); more = W.other(files, o['other'], T); kinds = np.repeat([0, 1, 2], [o['learn'], o['texts'], o['other']]); ids = np.concatenate([ids, more]); first = np.concatenate([first, np.ones(len(more), int)]); net = Q.Net(files.config, T); new = Far(0)
    E = tables(F.Grams(files), ids); x = torch.as_tensor(ids, device=dev).long().flatten(); N = len(x); log(N, 'tokens and their n-grams'); WAYS = ['original', 'published', f'thin {o["rank"]}', 'thin at full strength', f'joint {o["joint"]}', f'joint {o["thin"]}', *BOOKS]; H = [files(P + 'embed_tokens.weight')[x][:, None].repeat(1, B, 1).bfloat16()]; H += [H[0].clone() for _ in WAYS[1:]]; keep = dict(ids=ids, first=first, kinds=kinds); parts = Q.chunks(N, 4 * T); learn = parts[:max(1, o['learn'] // 4)]
    pool = concurrent.futures.ThreadPoolExecutor(1); pairs = lambda i: [(files.far.raw(k), new.raw(k)) for k in F.names(i, files.config['layer_types'][i] == 'linear_attention')]; ahead = pool.submit(pairs, 0)
    for i, L in Q.Loader(files, net, range(o['layers'])):
        ahead, both = pool.submit(pairs, i + 1) if i + 1 < o['layers'] else None, ahead.result(); fits = []
        for b, a in both: b, a = b.to(dev), a.to(dev); U, V, size, many, whole, good, _ = bayes(a, b, o['rank'], o['rounds']); fits.append((a.float() - b.float(), U, V, whole)); del a, b, U, V
        AO = [(L.A, L.O)] + [tuple(p + q for p, q in zip((L.A, L.O), F.spread_out(net, y, L.linear, L.A.shape[1]))) for y in ([f[0] for f in fits], [f[1] @ f[2].T * f[3] for f in fits], [f[1] @ f[2].T for f in fits])]
        R = o['rank']; XA, XO = torch.cat([f[2] * f[3] for f in fits[:-1]], 1), fits[-1][2] * fits[-1][3]; blocks = [torch.cat([f[1] if a == b else torch.zeros(len(f[1]), R, device=dev) for a in range(len(fits) - 1)], 1) for b, f in enumerate(fits[:-1])] + [fits[-1][1]]; YA, YO = F.spread_out(net, blocks, L.linear, L.A.shape[1]); G = [0, 0]
        for s in learn:  # the moments of the inputs of both matrices
            h = H[0][s].float(); h = net.lexical(h, E[0][s].to(dev).float() @ L.K, L) if L.K is not None else h; z, w = L.first(h); y = net.inside(z @ L.A + L.shift, L); G = [G[0] + z.T @ z, G[1] + y.T @ y]
        lost = []; keep[f'n{i}'] = L.first.n.cpu().numpy()  # with these the order of the dimensions in our file is found again, and the units of its inputs
        if L.linear: keep[f'norm{i}'] = L.norm.cpu().numpy()
        for r in (o['joint'], o['thin']): (Da, Ua, la), (Do, Uo, lo) = F.cut(XA, YA, G[0], r), F.cut(XO, YO, G[1], r); AO.append((L.A + Da @ Ua, L.O + Do @ Uo)); lost += [round(la, 3), round(lo, 3)]; keep |= {f'{k}-{r}-{i}': v.half().cpu().numpy() for k, v in dict(da=Da, ua=Ua, do=Do, uo=Uo).items()}
        del G, fits, both, XA, XO, YA, YO, blocks
        for j in range(len(WAYS)):
            A, O = AO[j] if j < len(AO) else AO[0]; e = E[j - len(AO) + 1] if j >= len(AO) else E[0]; M = copy.copy(L); M.A, M.O = A.contiguous(), O.contiguous()
            for s in parts: H[j][s] = net.layer(M, H[j][s].float(), e[s].to(dev).float() if L.K is not None else None).bfloat16()
        tests = slice(learn[-1].stop, N); size = lambda a, b: (a[tests].float() - b[tests].float()).square().mean().item()
        log(f'layer {i}: lost by joining', *lost, '| what is left of the difference:', ' '.join(f'{size(h, H[1]) / max(size(H[0], H[1]), 1e-30):.3f}' for h in H[2:6]), '| tables:', ' '.join(f'{size(h, H[0]) / H[0][tests].float().square().mean().item():.4f}' for h in H[6:]), f'{torch.cuda.max_memory_allocated() / 1e9:.1f} GB'); del AO, M, A, O
    end, head = Q.Gate(files, P + 'hyper_connection_mixer.', False).cuda(), files('lm_head.weight').float(); say = np.arange(T)[None] >= first[:, None] - 1; say[:, -1] = False; kind = torch.from_numpy(np.repeat(kinds, T)).to(dev).long(); rows = torch.from_numpy(np.flatnonzero(say)).to(dev); sums = torch.zeros(3, len(WAYS), 5, device=dev).double(); many = torch.bincount(kind[rows], minlength=3)
    for t in rows.split(128):
        p = [(end(h[t].float())[0] @ head.T).log_softmax(-1) for h in H[:2]]
        for j in range(len(WAYS)): q = p[j] if j < 2 else (end(H[j][t].float())[0] @ head.T).log_softmax(-1); sums[:, j].index_add_(0, kind[t], torch.stack([(p[1].exp() * (p[1] - q)).sum(1), (p[0].exp() * (p[0] - q)).sum(1), (p[1].argmax(1) == q.argmax(1)).float(), (p[0].argmax(1) == q.argmax(1)).float(), -q.gather(1, x[t + 1, None])[:, 0]], 1).double())
    for k, w in enumerate(('texts that chose the directions', 'other answers of Qwen4', 'many languages')):
        log(f'{w}: {int(many[k])} tokens')
        for n, v in zip(WAYS, (sums[k] / many[k].clamp(min=1)).tolist()): log(f'  {n:30s} from the fine-tuned model {v[0]:.5f}, same first word {v[2]:.4f}; from the original {v[1]:.5f}, {v[3]:.4f}; loss {v[4]:.4f}')
    np.savez(ARGS[1], **keep, sums=sums.cpu().numpy(), many=many.cpu().numpy()); log(ARGS[1], os.path.getsize(ARGS[1]))
if __name__ == '__main__': main()
