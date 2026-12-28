"""Rounds the experts of a layer of gpt-oss-20b so that all errors do the same harm, and tells the harm in texts that were not used. See oss.py and grad.py.
MORE: a second folder like WORK with texts that are only to learn from. WIDE: a folder of wide.py with the inputs of many more texts, without gradients"""
from oss import *
START = 53  # words that all chats begin with
BASE = dict(two=1, dA=.03, dB=.03, vA=.1, vB=.1, near=.3, prior=1000., own=1., ownA=16000., ownB=32000., lam=0., power=.5, price=1., cap=.5, most=7, zeros=1, second=.03, floor=1e-3, bias=1, refit=1, sort=1, batch=16, rows=48000, wide=1., most_wide=60000)
PART = 12000
def options(words): o = dict(BASE); o.update({k: type(BASE[k])(float(v)) for k, v in (w.split('=') for w in words)}); return o
def gram(x, w=None): x = x if w is None else x * w.sqrt()[:, None]; return x.T @ x
def merged(same, w): ids, at = same.unique(return_inverse=True); n = torch.arange(len(same), device=dev); return torch.full((len(ids),), len(same), device=dev).scatter_reduce(0, at, n, 'amin'), torch.zeros(len(ids), device=dev).index_add(0, at, w)  # equal rows once: which, and their weights
class Fit:
    """Steps and biases of the columns that fit best: Y is about c P + b in rows with weights w. The old step c counts like n0 rows"""
    def __init__(self): self.s = 0; self.x = 0
    def add(self, P, Y, w): self.s += float(w.sum()); self.x = self.x + torch.stack([w @ P, w @ Y, w @ P.square(), w @ (P * Y)]).double()
    def solve(self, c, n0=300.): p, y, pp, py = self.x / self.s; v = pp - p * p; k = (py - p * y + v * n0 / self.s * c) / (v * (1 + n0 / self.s)).clamp(min=1e-30); return k.float(), (y - k * p).float()
UNIT = torch.arange(H, device=dev).view(-1, 1, 16).expand(-1, 2, 16).reshape(-1)  # the hidden unit of every column of the first matrix
def columns_of(units): x = (units // 16 * 32 + units % 16).view(-1, 16); return torch.stack([x, x + 16], 1).reshape(-1)  # the columns of the first matrix for another order of the hidden units
class Rows:
    """What is known of all texts: kept on the disk"""
    def __init__(self, more=None, tests=8):
        self.folders = [WORK] + ([more] if more else []); d = [np.load(p + '/rows.npz') for p in self.folders]; self.counts = [len(x['ids']) for x in d]; self.ids, self.say = (np.concatenate([x[k] for x in d]) for k in ('ids', 'say')); self.first = np.concatenate([d[0]['first']] + [x['first'][1:] + self.counts[0] for x in d[1:]])
        self.n = len(self.ids); self.text = np.repeat(np.arange(len(self.first) - 1), np.diff(self.first)); self.place = np.arange(self.n) - self.first[self.text]; self.test = (self.text % tests == 0) & (self.text < len(d[0]['first']) - 1)
        some = os.environ.get('LEARN'); self.learn = ~self.test if not some else ~self.test & np.isin(self.text % tests, [int(x) for x in some.split(',')])  # LEARN=1,3,5: only these texts of every eight
        kinds = {}; kind = np.array([kinds.setdefault(self.ids[a:a + START].tobytes(), len(kinds)) for a in self.first[:-1]])  # beginnings that differ
        t = lambda x: torch.from_numpy(x).to(dev); self.t_test, self.t_learn, self.t_start, self.t_same = t(self.test), t(self.learn), t(self.place < START), t(kind[self.text] * START + self.place); self.answers = [int((self.say & k).sum()) for k in (self.learn, self.test)]  # words of the model to learn from, and to test with
    def load(self, name): return [(torch.from_numpy(np.array(np.load(f'{p}/{name}.npy', mmap_mode='r'))).to(dev), torch.from_numpy(np.load(f'{p}/{name}-size.npy')).to(dev).float()) for p in self.folders]
class Bench:
    def __init__(self, a, R):
        self.a, self.R = a, R; c, at = torch.empty(R.n, D, dtype=F16, device=dev), 0
        for k, (x, r) in enumerate(R.load(f'x-{a.l}')): y = x.float() * r[:, None]; del x; f = R.first[(R.first >= at) & (R.first <= at + len(y))]; y = y + Texts(np.diff(f)).attend(a, y); c[at:at + len(y)] = unit(y) * a.n2; at += len(y); del y
        self.c = c; self.best, self.share, score = (torch.cat(z) for z in zip(*(choose(a, x.float()) for x in c.split(50000)))); self.rank = torch.empty(R.n, E, dtype=torch.uint8, device=dev).scatter_(1, score.argsort(1, descending=True), torch.arange(E, dtype=torch.uint8, device=dev).expand(R.n, E)); self.groups = groups(self.best)
        g = R.load(f'g-{a.l}'); S = self.S = max(len(z) for z, _ in g); self.g = [torch.cat([z[s] for z, _ in g if len(z) > s]) for s in range(S)]; self.gs = [torch.cat([w[s] * (S / len(z))**.5 for z, w in g if len(z) > s]) for s in range(S)]; del g  # texts with fewer draws have them in the first ones, and larger
        lay = (R.t_learn & ~R.t_start).nonzero()[:, 0]; some = lay[torch.linspace(0, len(lay) - 1, 9000, device=dev).long()]; self.X = c[some].float(); self.LA = gram(self.X) / len(some); self.X = self.X[::3]; self.GG = self.spread(lay); self.GT = self.spread((R.t_test & ~R.t_start).nonzero()[:, 0])
        self.wide = None
        if 'WIDE' in os.environ and os.path.exists(f"{os.environ['WIDE']}/x-{a.l}.npy"):
            p = os.environ['WIDE']; first = np.load(p + '/rows.npz')['first']; x, r = np.load(f'{p}/x-{a.l}.npy', mmap_mode='r'), torch.from_numpy(np.load(f'{p}/x-{a.l}-size.npy')).to(dev).float(); n = int(os.environ.get('WIDE_TEXTS', len(first) - 1)); self.w = torch.empty(int(first[n]), D, dtype=F16, device=dev); i = 0
            while i < n:
                j = max(i + 1, int(np.searchsorted(first[:n + 1], first[i] + 60000, side='right')) - 1); u, v = int(first[i]), int(first[j]); y = torch.from_numpy(np.array(x[u:v])).to(dev).float() * r[u:v, None]; y = y + Texts(np.diff(first[i:j + 1])).attend(a, y); self.w[u:v] = unit(y) * a.n2; i = j
            late = torch.from_numpy(np.arange(first[n]) - np.repeat(first[:n], np.diff(first[:n + 1])) >= START).to(dev); best, share, _ = (torch.cat(z) for z in zip(*(choose(a, x.float()) for x in self.w.split(50000)))); self.wide = [(r[late[r]], share[r[late[r]], k[late[r]]]) for r, k in groups(best)]; log(f'layer {a.l}: {n} more texts, {len(self.w)} rows')
    def others(self, e, most):
        """The rows of an expert in the texts without gradients, and how much they count: one in the mean"""
        if self.wide is None: return None
        r, p = self.wide[e]
        if len(r) > most: q = torch.randperm(len(r), generator=torch.Generator(dev).manual_seed(e), device=dev)[:int(most)]; r, p = r[q], p[q]
        return (r, p / p.mean()) if len(r) > 50 else None
    def change(self, s, r):
        """How the logarithm of the share of a drawn word changes with the result of the layer in these rows"""
        g, z = self.g[s], self.gs[s]
        if len(g) == self.R.n: return g[r].float() * z[r, None]
        out = torch.zeros(len(r), D, device=dev); m = r < len(g); out[m] = g[r[m]].float() * z[r[m], None]; return out
    def spread(self, rows): return sum(gram(self.change(s, r)) for s in range(self.S) for r in rows.split(30000)) / self.S / len(rows)
    def rows(self, e, test, most=0):
        r, k = self.groups[e]; t = (self.R.t_test if test else self.R.t_learn)[r]; r, k = r[t], k[t]
        if most and len(r) > most:  # the common beginning stays
            s = self.R.t_start[r]; u = (~s).nonzero()[:, 0]
            if len(u) > most: u = u[torch.randperm(len(u), generator=torch.Generator(dev).manual_seed(e), device=dev)[:most]]; many = float((~s).sum()) / most; q = torch.cat([s.nonzero()[:, 0], u]); return r[q], self.share[r[q], k[q]], torch.cat([torch.ones(int(s.sum()), device=dev), torch.full((len(u),), many, device=dev)])
        return r, self.share[r, k], torch.ones(len(r), device=dev)
    def weights(self, l, p, m, start, o):
        """How much the rows count [rows]: for texts one in the mean. l: how much an error in a row matters by one draw. m: how many rows it stands for"""
        t = ~start; w = l / l[t].mean().clamp(min=1e-30) if t.any() else torch.ones_like(l); b = p**(2 * o['power']); w[t] = (w[t] + 1e-3)**o['lam'] * (b[t] / b[t].mean())**(1 - o['lam']); w[t] /= w[t].mean() if t.any() else 1; return w * m
    def light(self, es, sg, o, limit=99.):
        """Rounds experts. sg: SIGMA in millionths. Returns for every one: numbers, kinds, steps, bias of both matrices, and the harm by the calculation. Those that would surely need more bits than the limit are left out"""
        a, R, N, S = self.a, self.R, len(es), self.S; sg = sg * 1e-6; new = lambda *s: torch.empty(N, *s, device=dev); keep = []; W, U, V, c, v = new(D, 2 * H), new(D, D), new(2 * H, 2 * H) if o['two'] else None, new(2 * H), new(2 * H); guess = np.zeros(N)
        def steps(i, M, X, w): U[i] = factor(M, o['dA'] if W.shape[1:] == (D, 2 * H) else o['dB'], X, w); c[i] = torch.minimum(sg * v[i] * gmean(U[i].diagonal()), o['cap'] * W[i].square().mean(0).sqrt())
        def columns(i, M, damp):
            """How the results of the matrix matter: together, or each one alone"""
            if o['two']: V[i] = factor_even(M, damp); v[i] = V[i].diagonal()
            else: x = M.diagonal().rsqrt(); v[i] = x.clamp(max=float(x.median()) / o['floor'])
        def expert(e, order): A, ab, B, bb = a.expert(e); k = columns_of(order); return A[:, k], ab[k], B[order], bb
        for i, e in enumerate(es):
            A, ab, B, bb = a.expert(e); r, p, m = self.rows(e, False, o['rows']); start = R.t_start[r]; t = ~start; many = float(m[t].sum()); use = float((p[t]**2 * m[t]).sum()) / R.answers[0]; one = max(many, 1); parts = torch.arange(len(r), device=dev).split(PART)
            near = ((self.rank[:, e] >= TOP) & (self.rank[:, e] < 12) & R.t_learn & ~R.t_start).nonzero()[:, 0]; near = near[torch.randperm(len(near), generator=torch.Generator(dev).manual_seed(e), device=dev)[:6000]]; XN = self.c[near].float(); wd = self.others(e, o['most_wide']) if o['wide'] else None; n = o['own'] * many, o['near'] * len(near), o['prior'], o['wide'] * len(self.wide[e][0]) if wd else 0.; n1, n2, n3, n4 = (x / sum(n) for x in n)
            MY, sl, la, lb, k = torch.zeros(2 * H, 2 * H, device=dev), torch.zeros(2 * H, 2 * H, device=dev), torch.zeros(len(r), device=dev), torch.zeros(len(r), device=dev), 0; energy = torch.full((H,), 1e-12, device=dev)
            for q in parts:
                y = self.c[r[q]].float() @ A + ab; u = t[q]; energy += (m[q][u] * p[q][u].square()) @ hidden(y[u]).square()
                for s in range(S): g = self.change(s, r[q]) * p[q, None]; dy = hidden_back(y, g @ B.T); la[q] += dy.square().sum(1) / S; lb[q] += g.square().sum(1) / S; MY += gram(dy[u], m[q][u]) / S / R.answers[0]
            some = t.nonzero()[:, 0]; some = some[torch.linspace(0, max(len(some) - 1, 0), min(4000, len(some)), device=dev).long()]
            for X in (self.c[r[some]].float(), XN[:2000]): d = hidden_back(X @ A + ab, torch.ones(len(X), H, device=dev)); sl += gram(d); k += len(d)
            del y, g, dy, d; MY = (MY * many + sl / max(k, 1) * (B @ self.GG @ B.T)[UNIT][:, UNIT] * use * o['ownA']) / (many + o['ownA']); w, wb = self.weights(la, p, m, start, o), self.weights(lb, p, m, start, o); order = torch.arange(H, device=dev)
            if o['sort']:  # units that need about the same bits stand together: sixteen in the first matrix, four in the second
                order = (A.square().mean(0) * MY.diagonal().clamp(min=1e-30)).log().view(-1, 2, 16).mean(1).reshape(-1).argsort(descending=o['sort'] == 1)
                if o['sort'] > 2: order = order.view(-1, 16); order = order.gather(1, ((B.square() @ self.GG.diagonal()) * energy)[order].argsort(1, descending=o['sort'] == 4)).reshape(-1)
                k = columns_of(order); A, ab, B, MY = A[:, k], ab[k], B[order], MY[k][:, k]  # units that need about the same bits stand together
            W[i] = A; columns(i, MY, o['vA']); M = n2 * gram(XN) / max(len(near), 1) + n3 * self.LA; first, ws = merged(R.t_same[r[start]], w[start] * n1 / one) if start.any() else (None, None); begin = r[start][first] if start.any() else r[start]
            for q in parts: u = q[t[q]]; M += gram(self.c[r[u]].float(), w[u]) * (n1 / one)
            if wd:
                for q in torch.arange(len(wd[0]), device=dev).split(PART): M += gram(self.w[wd[0][q]].float(), wd[1][q]) * (n4 / len(wd[0]))
            steps(i, M, self.c[begin].float() if len(begin) else None, ws); wbs = merged(R.t_same[r[start]], wb[start] * n1 / one)[1] if start.any() else None; guess[i] = float((W[i].square().mean(0).sqrt() / c[i]).log2().mean()); keep.append((r, p, m, w, wb, near, (n1 / one, n2, n3, n4), use, many, order, begin, wbs, parts, wd)); del sl, MY, M
        dear = guess + .25 > limit; stay = [i for i in range(N) if not dear[i]]; out = [dict(e=e, skip=True, use=keep[i][7], guess=guess[i]) for i, e in enumerate(es) if dear[i]]
        if len(stay) < N: es, keep, guess = [es[i] for i in stay], [keep[i] for i in stay], guess[stay]; N = len(es); W = W[stay]; U = U[stay]; V = V[stay] if o['two'] else None; c, v = c[stay], v[stay]
        if not N: return out
        bit = torch.full((N,), o['price'] * 4 / 3 * sg**2, device=dev); qa, ka, ea = settle(W, U, c, bit, V, None if o['two'] else 1 / v, o['most'], o['zeros']); ca, abs_ = c, [None] * N; W = V = v = None; W, V, c, v = new(H, D), new(D, D) if o['two'] else None, new(D), new(D)
        for i, e in enumerate(es):
            r, p, m, w, wb, near, (n1, n2, n3, n4), use, many, order, begin, wbs, parts, wd = keep[i]; A, ab, B, bb = expert(e, order); ab2 = ab; t = ~R.t_start[r]; far = [(wd[0][q], wd[1][q]) for q in torch.arange(len(wd[0]), device=dev).split(PART)] if wd else []
            if o['refit'] and many > 50:
                fit = Fit()
                for q in parts: X = self.c[r[q]].float(); fit.add(X @ qa[i].float(), X @ A + ab, w[q])
                for q, u in far: X = self.w[q].float(); fit.add(X @ qa[i].float(), X @ A + ab, u * o['wide'])
                ca[i], ab2 = fit.solve(ca[i])
            abs_[i] = ab2; A2 = qa[i].float() * ca[i]; C, G, h2 = 0, 0, None
            for q, w in [(r[q[t[q]]], n1 * wb[q[t[q]]]) for q in parts] + [(near, torch.full((len(near),), n2 / max(len(near), 1), device=dev)), (None, torch.full((len(self.X),), n3 / len(self.X), device=dev)), (begin, wbs)]:
                if q is not None and not len(q): continue
                if q is begin: M = G.clone()
                X = self.X if q is None else self.c[q].float(); h, h2 = hidden(X @ A + ab), hidden(X @ A2 + ab2); C = C + h2.T @ (((h - h2) @ B) * w[:, None]); G = G + gram(h2, w)
            for q, u in far: X = self.w[q].float(); h, h2 = hidden(X @ A + ab), hidden(X @ A2 + ab2); u = u * (n4 / len(wd[0])); C = C + h2.T @ (((h - h2) @ B) * u[:, None]); x = gram(h2, u); G += x; M += x if len(begin) else 0
            if far and len(begin): h2 = hidden(self.c[begin].float() @ A2 + ab2)
            if not len(begin): M, h2 = G.clone(), None
            Q = G.double(); Q.diagonal().add_(o['second'] * M.diagonal().mean()); W[i] = B + torch.linalg.solve(Q, C.double()).float(); MG = sum(gram(self.change(s, r[u]) * p[u, None], m[u]) for s in range(S) for u in (q[t[q]] for q in parts)) / S / R.answers[0]
            columns(i, (MG * many + self.GG * use * o['ownB']) / (many + o['ownB']), o['vB']); steps(i, M, h2, wbs)
        qb, kb, eb = settle(W, U, c, bit, V, None if o['two'] else 1 / v, o['most'], o['zeros'])
        for i, e in enumerate(es):
            r, p, m, w, wb, near, _, use, many, order, begin, wbs, parts, wd = keep[i]; A, ab, B, bb = expert(e, order); ab2 = abs_[i]; t = ~R.t_start[r]
            if many > 50 and (o['refit'] or o['bias']):
                fit = Fit(); A2, B2 = qa[i].float() * ca[i], qb[i].float()
                for q in parts: X = self.c[r[q]].float(); fit.add(hidden(X @ A2 + ab2) @ B2, hidden(X @ A + ab) @ B + bb, wb[q])
                if wd:
                    for q in torch.arange(len(wd[0]), device=dev).split(PART): X = self.w[wd[0][q]].float(); fit.add(hidden(X @ A2 + ab2) @ B2, hidden(X @ A + ab) @ B + bb, wd[1][q] * o['wide'])
                if o['refit']: c[i], bb = fit.solve(c[i])
                else: y = fit.x / fit.s; bb = (y[1] - y[0] * c[i]).float()
            out.append(dict(e=e, qa=qa[i], ka=ka[i], ca=ca[i], ab=ab2, qb=qb[i], kb=kb[i], cb=c[i], bb=bb, harm=float(ea[i] + eb[i]) * .5e6, use=use, guess=guess[i]))
        return out
    def judge(self, x, test=True, most=0):
        """What a rounded expert does in the test texts: harm in millionths by every row, by the mean of the texts, of the beginning; relative error"""
        e = x['e']; A, ab, B, bb = self.a.expert(e); r, p, m = self.rows(e, test, most); start = self.R.t_start[r]; n = self.R.answers[test]
        if not len(r): return dict(row=0., text=0., start=0., rel=0.)
        A2, B2 = x['qa'].float() * x['ca'], x['qb'].float() * x['cb']; v, d2, z2, text = torch.zeros(len(r), device=dev), 0., 0., 0.
        for q in torch.arange(len(r), device=dev).split(PART):
            X = self.c[r[q]].float(); z = hidden(X @ A + ab) @ B + bb; d = (hidden(X @ A2 + x['ab']) @ B2 + x['bb'] - z) * p[q, None]; v[q] = sum((self.change(s, r[q]) * d).sum(1).square() for s in range(self.S)) / self.S * .5e6 / n * m[q]; d2 += float((d.square().sum(1) * m[q]).sum()); z2 += float(((z * p[q, None]).square().sum(1) * m[q]).sum()); u = ~start[q]; text += float((((d[u] @ self.GT) * d[u]).sum(1) * m[q][u]).sum()) * .5e6 / n
        return dict(row=float(v[~start].sum()), text=text, start=float(v[start].sum()), rel=(d2 / z2)**.5)
def bits(x): return size(x['ka']) * 8 / (2 * D * H), size(x['kb']) * 8 / (D * H), (size(x['ka']) + size(x['kb'])) * 8 / (3 * D * H)
def summary(res): y = lambda f: sum(f(x) for x in res); n = len(res); b = np.array([bits(x) for x in res]).mean(0); return f'bits A {b[0]:.3f} B {b[1]:.3f} all {b[2]:.3f}; harm: calculated {y(lambda x: x["harm"]):.0f}, test by row {y(lambda x: x["row"]):.0f}, text {y(lambda x: x["text"]):.0f}, start {y(lambda x: x["start"]):.0f}; relative error {np.average([x["rel"] for x in res], weights=[x["use"] + 1e-9 for x in res]):.3f}'
if __name__ == '__main__':
    # light.py LAYERS EXPERTS SIGMA "name=value,.." ..: tries several ways. SEEN=1: also what the errors do in the texts that were used
    R = Rows(os.environ.get('MORE')); f = Files(); layers = [int(x) for x in sys.argv[1].split(',')]; es = [int(x) for x in sys.argv[2].split(',')] if sys.argv[2] != 'all' else list(range(E)); total = {}
    for l in layers:
        b = Bench(Layer(f, l), R); log(f'layer {l}: {free():.1f} GB free')
        for spec in sys.argv[4:] or ['']:
            words = [w for w in spec.split(',') if w]; o = options([w for w in words if not w.startswith('s=')]); sg = float(next((w[2:] for w in words if w.startswith('s=')), sys.argv[3])); t = time.time(); res = []; torch.cuda.reset_peak_memory_stats()
            for i in range(0, len(es), o['batch']):
                for x in b.light(es[i:i + o['batch']], sg, o): seen = b.judge(x, False, 16000) if 'SEEN' in os.environ else None; x |= b.judge(x); res.append({k: x[k] for k in ('ka', 'kb', 'harm', 'use', 'row', 'text', 'start', 'rel', 'guess')} | (dict(seen=seen) if seen else {}))
            total.setdefault(spec, []).extend(res); torch.cuda.synchronize(); log(f'{l:2d} [{spec}]', summary(res), f'{time.time() - t:.0f} s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB; bits above the guess', ' '.join(f'{bits(x)[2] - x["guess"]:.2f}' for x in res))
            if seen: log('   in the texts that were used: by row', f'{sum(x["seen"]["row"] for x in res):.0f}, text {sum(x["seen"]["text"] for x in res):.0f}')
    for spec, res in total.items(): log(f'together [{spec}]', summary(res))
