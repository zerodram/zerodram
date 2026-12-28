"""far.py OUT.npz [name=value ..]: how much of a fine-tuned Qwen4 comes back when the thin matrices of bayes.py are added to the original. One layer after the other, all networks read the same texts;
what counts is how far their shares of the next words are from those of the published fine-tuned model. MODEL: folder of the original, LARGE: folder of large/ of the source, TEXTS: tokens, see below"""
import concurrent.futures, copy, json, math, os, sys, time
sys.path[:0] = [os.environ.get('LARGE', '/content/z/large'), os.path.dirname(os.path.abspath(__file__))]
import numpy as np, torch
import qwen4 as Q
from bayes import bayes
from delta import Far, get, url
dev, B, P = Q.dev, Q.B, Q.P; o = dict(rank=64, joint=64, thin=32, texts=12, length=1024, layers=40, rounds=25); o |= {k: int(v) for k, v in (w.split('=') for w in sys.argv[2:])}; start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); torch.set_grad_enabled(False)
def talks(path, n, T):
    """Texts that Qwen4-35B-A3B has written: [n, T] tokens, where its answers start"""
    if not os.path.exists(path):
        x, at, i = [], [], 0
        while len(x) < n and i < 40:  # thirty answers at a place of the collection, at most three of them, and a pause for the server
            r = json.loads(get(f'https://datasets-server.huggingface.co/rows?dataset=shisuiki%2FQwen4-35B-A3B-Traces&config=default&split=train&offset={(i * 30011 + 7) % 632000}&length=30'))['rows']; i += 1; old = len(x); time.sleep(3)
            for r in (y['row'] for y in r):
                p, a = r['prompt_token_ids'], r['response_token_ids']
                if len(p) < T // 2 and len(p) + len(a) >= T and len(x) < min(n, old + 3): x.append((p + a)[:T]); at.append(len(p)); log(r['source'], r['mode'], r['reasoning_effort'], len(p), len(a))
        np.savez(path, ids=np.array(x, 'i4'), first=np.array(at))
    d = np.load(path); assert d['ids'].shape[0] >= n and d['ids'].shape[1] >= T, f'{path} has only {d["ids"].shape}: another file'; return d['ids'][:n, :T], d['first'][:n]
class Net_Files:
    """The tensors of a published model straight from the network: the disk of the machine is slower"""
    def __init__(self, far): self.far, self.where, self.config, self.kept = far, far.map, json.loads(get(url(far.m, 'config.json')))['text_config'], {}
    def __call__(self, name, where=dev): t = self.kept[name] if name in self.kept else self.far.raw(name); return where.copy_(t) if torch.is_tensor(where) else t.to(where)
class Grams(Q.Grams):
    """The rows of the big table that some texts need: every shard is read once and only these rows of it stay"""
    def __init__(self, files):
        c, self.files = files.config, files; self.stop = c['eos_token_id'][0] if isinstance(c['eos_token_id'], list) else c['eos_token_id']; n, half = c['ngram_size'], ((1 << 63) - 1) // c['vocab_size'] // 2; self.factor = [2 * (Q.split((c.get('seed', 1234) + 0x9E3779B97F4A7C15 * (i + 1)) & Q.MASK) % half) + 1 for i in range(n)]; self.each = c['heads_per_ngram']; self.prime, self.first, x = [], [], c['ngram_vocab_size_base'] - 1
        while len(self.prime) < (n - 1) * self.each:
            x += 1
            if x % 2 and all(x % d for d in range(3, math.isqrt(x) + 1, 2)): self.first.append(sum(self.prime)); self.prime.append(x)
        p = P + 'layers.1.ple.ple_embedding.ngram_embedding.shard_'; self.names = [f'{p}{i}.weight' for i in range(sum(k.startswith(p) for k in files.where))]; at, h = files.far.head(files.where[self.names[0]]); self.size = h[self.names[0]]['shape'][0]
    def fetch(self, rows):
        flat = torch.as_tensor(rows).flatten(); out = torch.empty(len(flat), Q.UNIT, dtype=torch.bfloat16); order = flat.argsort(); ends = torch.bincount(flat // self.size, minlength=len(self.names)).cumsum(0).tolist()
        def one(i):
            o = order[ends[i - 1] if i else 0:ends[i]]
            if len(o): out[o] = self.files.far.raw(self.names[i])[flat[o] - i * self.size] if i < int(os.environ.get('SHARDS', 1 << 30)) else 0  # SHARDS: for tests
        with concurrent.futures.ThreadPoolExecutor(4) as pool: list(pool.map(one, range(len(ends))))
        return out.view(*rows.shape, Q.UNIT)
def names(i, linear): return [f'{P}layers.{i}.' + (f'linear_attn.{k}' if linear else f'self_attn.{k}') + '.weight' for k in (('in_proj_qkv', 'in_proj_z', 'out_proj') if linear else ('q_proj', 'k_proj', 'v_proj', 'o_proj'))]
def spread_out(net, x, linear, outs):
    """What has been added to the published matrices [outputs, inputs], at its places in A and O [inputs, outputs] of the engine's layers"""
    if linear: A = torch.zeros(outs, x[0].shape[1], device=dev); A[:len(x[0])] = x[0]; A[len(x[0]):len(x[0]) + len(x[1])] = x[1]; return A.T, x[2].T
    q, t = x[0].unflatten(0, (net.H, 2, net.HD)), net.turned; k, v = (y.unflatten(0, (net.G, net.HD)) for y in x[1:3]); A = torch.cat([y.flatten(0, 1) for y in (q[:, 0, t], k[:, t], v, q[:, 1])]); return torch.cat([A, torch.zeros(outs - len(A), A.shape[1], device=dev)]).T, x[3].T
def cut(X, Y, G, r):
    """The product X Y, [inputs, many] [many, outputs], with only r directions, those that matter most for inputs with the second moments G. And the part of the result that is lost"""
    X, Y, G = X.double(), Y.double(), G.double(); e, V = torch.linalg.eigh(X.T @ G @ X); e = e.clamp(min=1e-9 * e[-1]); half, back = (V * e.sqrt()) @ V.T, (V / e.sqrt()) @ V.T; Z = half @ Y; s, U = torch.linalg.eigh(Z @ Z.T); U = U[:, -r:]
    X, Y = X @ (back @ U), U.T @ Z; k = (X.square().sum(0) / Y.square().sum(1).clamp(min=1e-30)).clamp(min=1e-30)**.25; return (X / k).float(), (Y * k[:, None]).float(), 1 - (s[-r:].sum() / s.sum()).item()
def main():
    files = Net_Files(Far(1)); ids, first = talks(os.environ.get('TEXTS', '/content/w/qwen.npz'), o['texts'], o['length']); T = ids.shape[1]; net = Q.Net(files.config, T); new = Far(0)
    e = Grams(files); e = e.fetch(e.rows(ids)).flatten(2).flatten(0, 1); x = torch.as_tensor(ids, device=dev).long().flatten(); N = len(x); log(N, 'tokens and their n-grams')
    WAYS = 'original', 'published', f'thin {o["rank"]}', 'thin at full strength', f'joint {o["joint"]}', f'joint {o["thin"]}'; H = [files(P + 'embed_tokens.weight')[x][:, None].repeat(1, B, 1).bfloat16()]; H += [H[0].clone() for _ in WAYS[1:]]; keep = dict(ids=ids, first=first); parts = Q.chunks(N, 4 * T); pool = concurrent.futures.ThreadPoolExecutor(1); pairs = lambda i: [(files.far.raw(k), new.raw(k)) for k in names(i, files.config['layer_types'][i] == 'linear_attention')]; ahead = pool.submit(pairs, 0)
    for i, L in Q.Loader(files, net, range(o['layers'])):
        ahead, both = pool.submit(pairs, i + 1) if i + 1 < o['layers'] else None, ahead.result(); fits, seen = [], []
        for k, (b, a) in zip(names(i, L.linear), both):
            b, a = b.to(dev), a.to(dev); U, V, size, many, whole, good, _ = bayes(a, b, o['rank'], o['rounds']); fits.append((a.float() - b.float(), U, V, whole)); seen.append((k.split('.')[-2], many, round(good, 3), round(whole, 3))); del a, b, U, V
        AO = [(L.A, L.O)] + [tuple(p + q for p, q in zip((L.A, L.O), spread_out(net, y, L.linear, L.A.shape[1]))) for y in ([f[0] for f in fits], [f[1] @ f[2].T * f[3] for f in fits], [f[1] @ f[2].T for f in fits])]
        R = o['rank']; XA, XO = torch.cat([f[2] * f[3] for f in fits[:-1]], 1), fits[-1][2] * fits[-1][3]; blocks = [torch.cat([f[1] if a == b else torch.zeros(len(f[1]), R, device=dev) for a in range(len(fits) - 1)], 1) for b, f in enumerate(fits[:-1])] + [fits[-1][1]]; YA, YO = spread_out(net, blocks, L.linear, L.A.shape[1]); G = [0, 0]
        for s in parts:  # the moments of the inputs of both matrices
            h = H[0][s].float(); h = net.lexical(h, e[s].to(dev).float() @ L.K, L) if L.K is not None else h; z, w = L.first(h); y = net.inside(z @ L.A + L.shift, L); G = [G[0] + z.T @ z, G[1] + y.T @ y]
        lost = []; keep[f'n{i}'] = L.first.n.cpu().numpy()  # with these the order of the dimensions in our file is found again, and the units of its inputs
        if L.linear: keep[f'norm{i}'] = L.norm.cpu().numpy()
        for r in (o['joint'], o['thin']):
            (Da, Ua, la), (Do, Uo, lo) = cut(XA, YA, G[0], r), cut(XO, YO, G[1], r); AO.append((L.A + Da @ Ua, L.O + Do @ Uo)); lost += [round(la, 3), round(lo, 3)]
            if r == o['joint'] or r == o['thin']: keep |= {f'{k}{i}': v.half().cpu().numpy() for k, v in {f'{n}-{r}-': v for n, v in dict(da=Da, ua=Ua, do=Do, uo=Uo).items()}.items()}
        for j, (A, O) in enumerate(AO):
            M = copy.copy(L); M.A, M.O = A.contiguous(), O.contiguous()
            for s in parts: H[j][s] = net.layer(M, H[j][s].float(), e[s].to(dev).float() if L.K is not None else None).bfloat16()
        far = [((h.float() - H[1].float()).square().mean() / (H[0].float() - H[1].float()).square().mean()).item() for h in H]
        log(f'layer {i}:', ' '.join(map(str, seen)).replace("'", ''), 'lost by joining', *lost, '| what is left of the difference:', ' '.join(f'{f:.3f}' for f in far), f'{torch.cuda.max_memory_allocated() / 1e9:.1f} GB'); del AO, G, fits, XA, XO, YA, YO, blocks
    end, head = Q.Gate(files, P + 'hyper_connection_mixer.', False).cuda(), files('lm_head.weight').float(); say = np.arange(T)[None] >= first[:, None] - 1; say[:, -1] = False; rows = torch.from_numpy(np.flatnonzero(say)).to(dev); sums = torch.zeros(len(WAYS), 4, device=dev).double()
    for t in rows.split(512):
        p = [(end(h[t].float())[0] @ head.T).log_softmax(-1) for h in H]
        for j, q in enumerate(p): sums[j] += torch.stack([(p[1].exp() * (p[1] - q)).sum(1).sum(), (p[0].exp() * (p[0] - q)).sum(1).sum(), (p[1].argmax(1) == q.argmax(1)).sum(), -q.gather(1, x[t + 1, None]).sum()])
    for n, v in zip(WAYS, (sums / len(rows)).tolist()): log(f'{n:22s} from the published fine-tuned model {v[0]:.5f}, from the original {v[1]:.5f}, same first word as the fine-tuned {v[2]:.4f}, loss {v[3]:.4f}')
    np.savez(sys.argv[1], **keep); log(sys.argv[1], os.path.getsize(sys.argv[1]))
if __name__ == '__main__': main()
