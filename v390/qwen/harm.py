"""harm.py MODEL.zdram [name=value ..]: what the rounding of Qwen4's table of n-grams does to the answers. Our file reads texts, once with the rows of the original table and then with rounded ones; all other weights
are the same. Needs no GPU: an engine changed by hook.py, 9 GB of memory. The table, 41 GB, passes through the network once, and only the rows of the texts stay (OUT, for another run).
Texts: answers of Qwen4 itself (shisuiki/Qwen4-35B-A3B-Traces), and those of TEXTS, a file of glimmer_texts.py, written with the tokens of this model"""
import ctypes as C, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('LARGE', '/content/z/large'), HERE + '/../swift', HERE]
os.environ.setdefault('DEVICE', 'cpu')
import compress; compress.dev = 'cpu'
import numpy as np, torch, zerodram as zd
import qwen4 as Q
from delta import Far
from far import Net_Files, Grams, talks
o = dict(own=6, texts=2, length=256, rows=1 << 13, laps=8, memory=8000); o |= {k: int(v) for k, v in (w.split('=') for w in sys.argv[2:])}; start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); torch.set_grad_enabled(False); torch.set_num_threads(os.cpu_count())
def code(step, count, window): return type('Code', (Q.Code,), dict(STEP=step, COUNT=count, WINDOW=window))
def learn(cls, x, laps):
    gen = torch.Generator().manual_seed(0); c = cls(torch.randn(1 << cls.WINDOW, cls.COUNT, generator=gen)); part = 1 << 20 - cls.WINDOW
    for lap in range(laps):
        total, count, error = torch.zeros_like(c.book), torch.zeros(len(c.book)), 0.
        for s in x.split(part): k, y = c.search(s).flatten(), s.reshape(-1, cls.COUNT); total.index_add_(0, k, y); count.index_add_(0, k, torch.ones(len(k))); error += (y - c.book[k]).square().sum().item()
        lost = count < 2; c.book = torch.where(lost[:, None], c.book * .9 + .3 * torch.randn(c.book.shape, generator=gen), total / count.clamp(min=1)[:, None])
    return c, error / x.square().sum().item()
def main():
    T, out = o['length'], os.environ.get('OUT', '/content/w/harm-rows.npz'); m = zd.Model(sys.argv[1], 0, 0, o['memory'] * 10**6)
    own, first = talks(os.environ.get('OWN', '/content/w/qwen.npz'), o['own'], 512); a = [max(0, min(f - 32, 512 - T)) for f in first]; ids, kinds = [x[i:i + T] for x, i in zip(own, a)], ['Qwen4 itself'] * len(own)  # the end of the question and the answer
    z = np.load(os.environ.get('TEXTS', '/content/w/texts2.npz')); names = [str(x) for x in z['names']]
    from transformers import AutoTokenizer
    other = AutoTokenizer.from_pretrained(os.environ.get('WORDS', '/content/muse'))  # the tokens of these texts
    for k in ('italian', 'code', 'pages', 'public code', 'public chat'):
        for i in [i for i, n in enumerate(names) if n == k][-o['texts']:]: ids.append(np.array(m.encode(other.decode(z['test'][i][2:])))[:T]); kinds.append(k)
    ids = np.stack(ids).astype('i8'); g = Grams(Net_Files(Far(1))); rows = g.rows(ids); one = np.unique(rows); total = g.first[-1] + g.prime[-1]; log(ids.shape, {k: kinds.count(k) for k in dict.fromkeys(kinds)}, len(one), 'rows of', total)
    if not os.path.exists(out) or not np.array_equal(np.load(out)['one'], one):
        some = np.random.default_rng(0).integers(0, total, o['rows']); size = np.concatenate([np.arange(a, a + 512) for a in g.first]); got = g.fetch(torch.as_tensor(np.concatenate([one, some, size]))).float().numpy(); np.savez(out, one=one, some=some, got=got); log('rows of the original')
    d = np.load(out); got, some = d['got'], d['some']; n = len(one); head = lambda r: np.searchsorted(g.first, r, 'right') - 1; scale = np.sqrt((got[n + len(some):].reshape(len(g.first), -1)**2).mean(1)); e = got[:n]; unit = scale[head(one)][:, None]; x = torch.as_tensor(got[n:n + len(some)] / scale[head(some)][:, None]); y = torch.as_tensor(e / unit); ways = {'original': e, 'the file': None}
    for name, way in {'2 bits': (4, 2, 11), '3 bits': (3, 1, 10)}.items():
        c, error = learn(code(*way), x, o['laps']); r = torch.cat([c.book[c.search(v)].flatten(1) for v in y.split(1 << 20 - way[2])]); ways[name] = (r.numpy() * unit).astype('f'); log(name, f'error of the book {error:.4f}, in the texts {((r - y).square().sum() / y.square().sum()).item():.4f}')
    ways['original, 1.5 bits again'] = None; m.dll.zd_rows.argtypes = [C.c_void_p, C.c_void_p, C.c_int64, C.c_void_p]; seen = np.zeros(2, 'i8'); H = {}; at = one.astype('i8')
    c, error = learn(code(3, 2, 10), x, o['laps']); r = torch.cat([c.book[c.search(v)].flatten(1) for v in y.split(1 << 10)]); ways['original, 1.5 bits again'] = (r.numpy() * unit).astype('f'); log('1.5 bits', f'error of the book {error:.4f}, in the texts {((r - y).square().sum() / y.square().sum()).item():.4f}')
    for name, v in ways.items():
        v = None if v is None else np.ascontiguousarray(v, 'f'); assert not m.dll.zd_rows(at.ctypes.data, v.ctypes.data if v is not None else at.ctypes.data, len(at) if v is not None else 0, seen.ctypes.data); h = []
        for t in ids:
            with m.session(T + 32) as s: h.append(np.concatenate([zd.run([(s, t[i:i + 256])])[0] for i in range(0, T, 256)]))
        H[name] = np.stack(h); assert not m.dll.zd_rows(at.ctypes.data, at.ctypes.data, 0, seen.ctypes.data); log(name, 'was read; rows that were exchanged, and that were not:', seen.tolist(), 'states differ by', float(((H[name] - H['original'])**2).mean() / (H['original']**2).mean()))
    np.savez(out.replace('rows', 'states'), ids=ids, kinds=kinds, **{f'h{i}': H[k] for i, k in enumerate(H)}); S = np.zeros((len(ids), len(H), 3))
    for t in range(len(ids)):
        for i in range(16, T - 1, 64):
            j = min(i + 64, T - 1); p = [torch.as_tensor(m.scores(H[k][t, i:j])).log_softmax(-1) for k in H]; want = torch.as_tensor(ids[t, i + 1:j + 1])[:, None]
            for w, q in enumerate(p): S[t, w] += [(p[0].exp() * (p[0] - q)).sum().item(), (p[0].argmax(1) == q.argmax(1)).sum().item(), -q.gather(1, want).sum().item()]
    S /= T - 17; kind = np.array(kinds)
    for k in [*dict.fromkeys(kinds), None]:
        for w, name in enumerate(H): v = S[kind == k if k else kind != ''].mean(0)[w]; log(f'{k or "all":14s} {name:26s} divergence {v[0]:.5f}, same first word {v[1]:.4f}, loss {v[2]:.4f}')
if __name__ == '__main__': main()
