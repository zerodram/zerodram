"""far.py OUT.npz [name=value ..]: how much of a fine-tuned Qwen4 comes back when the thin matrices of bayes.py are added to the original. One layer after the other, all networks read the same texts;
what counts is how far their shares of the next words are from those of the published fine-tuned model. MODEL: folder of the original, LARGE: folder of large/ of the source, TEXTS: tokens, see below"""
import copy, json, os, sys, time
sys.path[:0] = [os.environ.get('LARGE', '/content/z/large'), os.path.dirname(os.path.abspath(__file__))]
import numpy as np, torch
import qwen4 as Q
from bayes import bayes
from delta import Far, get
dev, B, P = Q.dev, Q.B, Q.P; o = dict(rank=32, joint=32, thin=16, texts=16, length=1024, layers=40, rounds=30); o |= {k: int(v) for k, v in (w.split('=') for w in sys.argv[2:])}; start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); torch.set_grad_enabled(False)
def talks(path, n, T):
    """Texts that Qwen4-35B-A3B has written: [n, T] tokens, where its answers start"""
    if not os.path.exists(path):
        x, at, i = [], [], 0
        while len(x) < n and i < 4 * n:
            r = json.loads(get(f'https://datasets-server.huggingface.co/rows?dataset=shisuiki%2FQwen4-35B-A3B-Traces&config=default&split=train&offset={i * 3001 + 7}&length=1'))['rows'][0]['row']; i += 1; p, a = r['prompt_token_ids'], r['response_token_ids']
            if len(p) < T // 2 and len(p) + len(a) >= T: x.append((p + a)[:T]); at.append(len(p)); log(r['source'], r['mode'], r['reasoning_effort'], len(p), len(a))
        np.savez(path, ids=np.array(x, 'i4'), first=np.array(at))
    d = np.load(path); return d['ids'][:n, :T], d['first'][:n]
def names(i, linear): return [f'{P}layers.{i}.' + (f'linear_attn.{k}' if linear else f'self_attn.{k}') + '.weight' for k in (('in_proj_qkv', 'in_proj_z', 'out_proj') if linear else ('q_proj', 'k_proj', 'v_proj', 'o_proj'))]
def spread_out(net, x, linear, outs):
    """What has been added to the published matrices [outputs, inputs], at its places in A and O [inputs, outputs] of the engine's layers"""
    if linear: A = torch.zeros(outs, net.D, device=dev); A[:len(x[0])] = x[0]; A[len(x[0]):len(x[0]) + len(x[1])] = x[1]; return A.T, x[2].T
    q, t = x[0].unflatten(0, (net.H, 2, net.HD)), net.turned; k, v = (y.unflatten(0, (net.G, net.HD)) for y in x[1:3]); A = torch.cat([y.flatten(0, 1) for y in (q[:, 0, t], k[:, t], v, q[:, 1])]); return torch.cat([A, torch.zeros(outs - len(A), net.D, device=dev)]).T, x[3].T
def cut(D, G, r):
    """D [inputs, outputs] as a product [inputs, r] [r, outputs] that is best for inputs with the second moments G"""
    e, V = torch.linalg.eigh(G.double() + torch.eye(len(G), device=dev) * G.trace().double() / len(G) * 1e-3); half, back = (V * e.sqrt()) @ V.T, (V / e.sqrt()) @ V.T; X = half @ D.double(); s, U = torch.linalg.eigh(X @ X.T); U = U[:, -r:]; return (back @ U).float(), (U.T @ X).float(), 1 - (s[-r:].sum() / s.sum()).item()
def main():
    files = Q.Files(os.environ.get('MODEL', '/content/q')); ids, first = talks(os.environ.get('TEXTS', '/content/w/qwen.npz'), o['texts'], o['length']); T = ids.shape[1]; net = Q.Net(files.config, T); new = Far(0)
    e = Q.Grams(files); e = e.fetch(e.rows(ids)).flatten(2).flatten(0, 1); x = torch.as_tensor(ids, device=dev).long().flatten(); N = len(x); log(N, 'tokens and their n-grams')
    WAYS = 'original', 'published', f'thin {o["rank"]}', 'thin at full strength', f'joint {o["joint"]}', f'joint {o["thin"]}'; H = [files(P + 'embed_tokens.weight')[x][:, None].repeat(1, B, 1).bfloat16()]; H += [H[0].clone() for _ in WAYS[1:]]; keep = {}; parts = Q.chunks(N, 8 * T)
    for i, L in Q.Loader(files, net, range(o['layers'])):
        have = names(i, L.linear); fits, seen = [], []
        for k in have:
            b = files(k, 'cpu').to(dev); a = new.raw(k).to(dev); U, V, size, many, whole, good, _ = bayes(a, b, o['rank'], o['rounds']); fits.append((a.float() - b.float(), U @ V.T, whole)); seen.append((k.split('.')[-2], many, round(good, 3), round(whole, 3))); del a, b, U, V
        AO = [(L.A, L.O)] + [tuple(p + q for p, q in zip((L.A, L.O), spread_out(net, y, L.linear, L.A.shape[1]))) for y in ([f[0] for f in fits], [f[1] * f[2] for f in fits], [f[1] for f in fits])]
        dA, dO = AO[2][0] - L.A, AO[2][1] - L.O; G = [0, 0]; hook = lambda k, v: v
        for s in parts:  # the moments of the inputs of both matrices
            h = H[0][s].float(); h = net.lexical(h, e[s].to(dev).float() @ L.K, L) if L.K is not None else h; z, w = L.first(h); y = net.inside(z @ L.A + L.shift, L); G = [G[0] + z.T @ z, G[1] + y.T @ y]
        lost = []
        for r in (o['joint'], o['thin']):
            (Da, Ua, la), (Do, Uo, lo) = cut(dA, G[0], r), cut(dO, G[1], r); AO.append((L.A + Da @ Ua, L.O + Do @ Uo)); lost += [round(la, 3), round(lo, 3)]
            if r == o['joint']: keep |= {f'{k}{i}': v.cpu().numpy() for k, v in dict(da=Da, ua=Ua, do=Do, uo=Uo).items()}
        for j, (A, O) in enumerate(AO):
            M = copy.copy(L); M.A, M.O = A.contiguous(), O.contiguous()
            for s in parts: H[j][s] = net.layer(M, H[j][s].float(), e[s].to(dev).float() if L.K is not None else None).bfloat16()
        far = [((h.float() - H[1].float()).square().mean() / (H[0].float() - H[1].float()).square().mean()).item() for h in H]
        log(f'layer {i}:', ' '.join(map(str, seen)).replace("'", ''), 'lost by joining', *lost, '| what is left of the difference:', ' '.join(f'{f:.3f}' for f in far), f'{torch.cuda.max_memory_allocated() / 1e9:.1f} GB'); del AO, dA, dO, G, fits
    end, head = Q.Gate(files, P + 'hyper_connection_mixer.', False).cuda(), files('lm_head.weight').float(); say = np.arange(T)[None] >= first[:, None] - 1; say[:, -1] = False; rows = torch.from_numpy(np.flatnonzero(say)).to(dev); sums = torch.zeros(len(WAYS), 4, device=dev).double()
    for t in rows.split(512):
        p = [(end(h[t].float())[0] @ head.T).log_softmax(-1) for h in H]
        for j, q in enumerate(p): sums[j] += torch.stack([(p[1].exp() * (p[1] - q)).sum(1).sum(), (p[0].exp() * (p[0] - q)).sum(1).sum(), (p[1].argmax(1) == q.argmax(1)).sum(), -q.gather(1, x[t + 1, None]).sum()])
    for n, v in zip(WAYS, (sums / len(rows)).tolist()): log(f'{n:22s} from the published fine-tuned model {v[0]:.5f}, from the original {v[1]:.5f}, same first word as the fine-tuned {v[2]:.4f}, loss {v[3]:.4f}')
    np.savez(sys.argv[1], **{k: v.astype('f2') if np.abs(v).max() < 6e4 else v for k, v in keep.items()}); log(sys.argv[1], os.path.getsize(sys.argv[1]))
if __name__ == '__main__': main()
