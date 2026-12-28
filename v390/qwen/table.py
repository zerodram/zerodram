"""table.py [name=value ..]: what the rounding of Qwen4's table of n-grams costs. The original network reads texts with the original table and with rounded ones, everything else stays exact.
Texts: answers of Qwen4 itself, and texts in many languages (TALKS: those of gen.py). LARGE: folder of large/ of the source. The weights come straight from the network"""
import concurrent.futures, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('LARGE', '/content/z/large'), HERE + '/../swift']
import numpy as np, torch
import qwen4 as Q
from delta import Far, get, url
from far import Net_Files, Grams, talks
dev, B, P = Q.dev, Q.B, Q.P; o = dict(texts=12, length=1024, layers=40, rows=1 << 15, laps=16); o |= {k: int(v) for k, v in (w.split('=') for w in sys.argv[1:])}; start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); torch.set_grad_enabled(False)
def code(step, count, window): return type('Code', (Q.Code,), dict(STEP=step, COUNT=count, WINDOW=window))
def learn(cls, x, laps):
    """A book for rows like these, as Q.Code.learn, in less memory"""
    gen = torch.Generator(dev).manual_seed(0); c = cls(torch.randn(1 << cls.WINDOW, cls.COUNT, generator=gen, device=dev)); part = 1 << 22 - cls.WINDOW
    for lap in range(laps):
        total, count, error = torch.zeros_like(c.book), torch.zeros(len(c.book), device=dev), 0.
        for s in x.split(part): k, y = c.search(s).flatten(), s.reshape(-1, cls.COUNT); total.index_add_(0, k, y); count.index_add_(0, k, torch.ones(len(k), device=dev)); error += (y - c.book[k]).square().sum().item()
        lost = count < 8; c.book = torch.where(lost[:, None], c.book * .9 + .3 * torch.randn(c.book.shape, generator=gen, device=dev), total / count.clamp(min=1)[:, None])
    return c, error / x.square().sum().item()
def other(files, n, T):
    """Texts in many languages, of another model, with the tokens of this one"""
    from tokenizers import Tokenizer
    d = np.load(os.environ.get('TALKS', '/content/w/talks.npz')); a = Tokenizer.from_file(os.environ.get('MODEL', '/content/m') + '/tokenizer.json'); b = Tokenizer.from_str(get(url(files.far.m, 'tokenizer-compat/tokenizer.json')).decode()); f, p = d['first'], d['prompt']
    text = '\n\n'.join(a.decode(d['ids'][f[i] + p[i]:f[i + 1]].tolist()) for i in range(len(p))); ids = np.array(b.encode(text, add_special_tokens=False).ids); some = np.linspace(0, len(ids) - T, n).astype(int); log(len(ids), 'tokens in other languages; one row begins:', repr(b.decode(ids[some[1]:some[1] + 30].tolist()))); return np.stack([ids[i:i + T] for i in some])
def main():
    files = Net_Files(Far(1)); T = o['length']; ids, first = talks(os.environ.get('TEXTS', '/content/w/qwen.npz'), o['texts'], T); more = other(files, o['texts'], T); own = len(ids); ids = np.concatenate([ids, more]); first = np.concatenate([first, np.ones(len(more), int)]); net = Q.Net(files.config, T); g = Grams(files); total = g.first[-1] + g.prime[-1]
    rows = g.rows(ids); heads = rows.shape[-1]; flat = torch.as_tensor(rows).flatten(); some = torch.from_numpy(np.random.default_rng(0).integers(0, total, o['rows'])); size = torch.cat([torch.arange(a, a + 512) for a in g.first]); got = g.fetch(torch.cat([flat, some, size])).float(); log('rows of the table')
    scale = got[len(flat) + len(some):].view(len(g.first), -1).square().mean(1).sqrt(); e = got[:len(flat)]; x = (got[len(flat):len(flat) + len(some)] / scale[torch.bucketize(some, torch.tensor(g.first), right=True) - 1][:, None]).to(dev); unit = scale[torch.arange(len(flat)) % heads][:, None]; _, same = flat.unique(return_inverse=True); at = torch.empty(int(same.max()) + 1, dtype=torch.long).scatter_(0, same, torch.arange(len(flat))); E = {'original': e}
    print('kurtosis of the numbers in a row', (x**4).mean().item() / x.square().mean().item()**2, 'spread of the sizes of the rows', x.square().mean(1).sqrt().std().item())
    for name, way in {'1.5 bits, as today': (3, 2, 10), '2 bits': (4, 2, 11), '2.5 bits': (5, 2, 12), '3 bits': (3, 1, 10)}.items():
        c, error = learn(code(*way), x, o['laps']); y = (e / unit)[at]; z = torch.cat([c.book[c.search(v.to(dev))].flatten(1).cpu() for v in y.split(1 << 22 - way[2])]); E[name] = z[same] * unit; log(name, f'error of the book {error:.4f}, in the texts {((z - y).square().sum() / y.square().sum()).item():.4f}, {total * 128 * way[0] / way[1] / 8e9:.2f} GB'); torch.cuda.empty_cache()
    gen = torch.Generator().manual_seed(1); E['original, disturbed by .1%'] = e * (1 + .03 * torch.randn(e.shape, generator=gen)); E = {k: v.view(-1, heads * Q.UNIT).bfloat16() for k, v in E.items()}; WAYS = list(E); del got, e, x; torch.cuda.empty_cache()
    x = torch.as_tensor(ids, device=dev).long().flatten(); N = len(x); H = [files(P + 'embed_tokens.weight')[x][:, None].repeat(1, B, 1).bfloat16()]; H += [H[0].clone() for _ in WAYS[1:]]; parts = Q.chunks(N, 4 * T)
    for i, L in Q.Loader(files, net, range(o['layers'])):
        for h, e in zip(H, E.values()):
            for s in parts: h[s] = net.layer(L, h[s].float(), e[s].to(dev).float() if L.K is not None else None).bfloat16()
        log(f'layer {i}: part of the state that is different:', ' '.join(f'{((h.float() - H[0].float()).square().mean() / H[0].float().square().mean()).item():.4f}' for h in H[1:]), f'{torch.cuda.max_memory_allocated() / 1e9:.1f} GB')
    end, head = Q.Gate(files, P + 'hyper_connection_mixer.', False).cuda(), files('lm_head.weight').float(); say = np.arange(T)[None] >= first[:, None] - 1; say[:, -1] = False; kind = torch.from_numpy(np.repeat(np.arange(len(ids)) >= own, T)).to(dev).long(); rows = torch.from_numpy(np.flatnonzero(say)).to(dev); sums, many = torch.zeros(2, len(WAYS), 3, device=dev).double(), torch.bincount(kind[rows], minlength=2)
    for t in rows.split(512):
        p = [(end(h[t].float())[0] @ head.T).log_softmax(-1) for h in H]
        for j, q in enumerate(p): sums[:, j].index_add_(0, kind[t], torch.stack([(p[0].exp() * (p[0] - q)).sum(1), (p[0].argmax(1) == q.argmax(1)).float(), -q.gather(1, x[t + 1, None])[:, 0]], 1).double())
    for k, w in enumerate(('answers of Qwen4', 'many languages')):
        for n, v in zip(WAYS, (sums[k] / many[k]).tolist()): log(f'{w}, {n:28s} divergence {v[0]:.5f}, same first word {v[1]:.4f}, loss {v[2]:.4f}')
    np.savez(os.environ.get('OUT', '/content/w/table.npz'), ids=ids, first=first, sums=sums.cpu().numpy(), many=many.cpu().numpy())
if __name__ == '__main__': main()
