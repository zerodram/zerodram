"""Rounds the experts of a layer of gpt-oss-20b so that all errors do the same harm, and tells the harm in texts that were not used. See oss.py and grad.py"""
from oss import *
START = 53  # words that all chats begin with
BASE = dict(two=1, dA=.1, dB=.1, vA=.1, vB=.1, near=.3, prior=1000., own=1., ownA=2000., ownB=4000., lam=0., power=.5, price=1., cap=.5, most=7, zeros=1, second=.03, floor=1e-3, bias=1, refit=1, batch=16, rows=16000)
def options(words): o = dict(BASE); o.update({k: type(BASE[k])(float(v)) for k, v in (w.split('=') for w in words)}); return o
def gram(x, w=None): x = x if w is None else x * w.sqrt()[:, None]; return x.T @ x
def refit(P, Y, w, c, n0=300.):
    """Steps and biases of the columns that fit best: Y is about c P + b in rows with weights w. The old step c counts like n0 rows"""
    s = w.sum(); mp, my = (w @ P) / s, (w @ Y) / s; P, Y = P - mp, Y - my; v = w @ P.square(); c = (w @ (P * Y) + v * n0 / s * c) / (v * (1 + n0 / s)).clamp(min=1e-30); return c, my - c * mp
UNIT = torch.arange(H, device=dev).view(-1, 1, 16).expand(-1, 2, 16).reshape(-1)  # the hidden unit of every column of the first matrix
class Rows:
    """What is known of all texts: kept on the disk"""
    def __init__(self, tests=8):
        d = np.load(WORK + '/rows.npz'); self.first, self.say, self.ids = d['first'], d['say'], d['ids']; self.n = len(self.ids); self.text = np.repeat(np.arange(len(self.first) - 1), np.diff(self.first)); self.place = np.arange(self.n) - self.first[self.text]; self.test = self.text % tests == 0
        some = os.environ.get('LEARN'); self.learn = ~self.test if not some else ~self.test & np.isin(self.text % tests, [int(x) for x in some.split(',')])  # LEARN=1,3,5: only these texts of every eight
        t = lambda x: torch.from_numpy(x).to(dev); self.t_test, self.t_learn, self.t_start = t(self.test), t(self.learn), t(self.place < START); self.answers = [int((self.say & k).sum()) for k in (self.learn, self.test)]  # words of the model to learn from, and to test with
    def load(self, name, where=slice(None), s=()): return torch.from_numpy(np.array(np.load(WORK + f'/{name}.npy', mmap_mode='r')[(*s, where)])).to(dev), torch.from_numpy(np.load(WORK + f'/{name}-size.npy')[(*s, where)]).to(dev).float()
class Bench:
    def __init__(self, a, R):
        self.a, self.R = a, R; x, r = R.load(f'x-{a.l}'); texts = Texts(np.diff(R.first)); g, s = R.load(f'g-{a.l}'); self.g, self.gs = g, s  # changes [samples, rows, D], their sizes
        y = x.float() * r[:, None]; del x; y = y + texts.attend(a, y); c = self.c = (unit(y) * a.n2).half(); del y; self.best, self.share, score = choose(a, c.float()); self.rank = torch.empty(R.n, E, dtype=torch.uint8, device=dev).scatter_(1, score.argsort(1, descending=True), torch.arange(E, dtype=torch.uint8, device=dev).expand(R.n, E)); self.groups = groups(self.best); learn = R.t_learn & ~R.t_start; lay = learn.nonzero()[:, 0]
        some = lay[torch.linspace(0, len(lay) - 1, 9000, device=dev).long()]; self.X = c[some].float(); self.LA = gram(self.X) / len(some); self.X = self.X[::3]; self.GG = sum(gram(g[i][lay[j:j + 30000]].float() * s[i][lay[j:j + 30000], None]) for i in range(len(g)) for j in range(0, len(lay), 30000)) / len(g) / len(lay)
        test = (R.t_test & ~R.t_start).nonzero()[:, 0]; self.GT = sum(gram(g[i][test].float() * s[i][test, None]) for i in range(len(g))) / len(g) / len(test)
    def rows(self, e, test, most=0):
        r, k = self.groups[e]; t = (self.R.t_test if test else self.R.t_learn)[r]; r, k = r[t], k[t]
        if most and len(r) > most:  # the common beginning stays
            s = self.R.t_start[r]; u = (~s).nonzero()[:, 0]
            if len(u) > most: u = u[torch.randperm(len(u), generator=torch.Generator(dev).manual_seed(e), device=dev)[:most]]; many = float((~s).sum()) / most; q = torch.cat([s.nonzero()[:, 0], u]); return r[q], self.share[r[q], k[q]], torch.cat([torch.ones(int(s.sum()), device=dev), torch.full((len(u),), many, device=dev)])
        return r, self.share[r, k], torch.ones(len(r), device=dev)
    def weights(self, l, p, m, start, o):
        """How much the rows count [rows]: for texts one in the mean. l: how much an error in a row matters by one draw. m: how many rows it stands for"""
        t = ~start; w = l / l[t].mean().clamp(min=1e-30) if t.any() else torch.ones_like(l); b = p**(2 * o['power']); w[t] = (w[t] + 1e-3)**o['lam'] * (b[t] / b[t].mean())**(1 - o['lam']); w[t] /= w[t].mean() if t.any() else 1; return w * m
    def light(self, es, sg, o):
        """Rounds experts. sg: SIGMA in millionths. Returns for every one: numbers, kinds, steps, bias of both matrices, and the harm by the calculation"""
        a, R, N, S = self.a, self.R, len(es), len(self.g); sg = sg * 1e-6; new = lambda *s: torch.empty(N, *s, device=dev); bit = torch.full((N,), o['price'] * 4 / 3 * sg**2, device=dev); keep = []; W, U, V, c, v = new(D, 2 * H), new(D, D), new(2 * H, 2 * H) if o['two'] else None, new(2 * H), new(2 * H)
        def steps(i, M, X, w): U[i] = factor(M, o['dA'] if W.shape[1:] == (D, 2 * H) else o['dB'], X, w); c[i] = torch.minimum(sg * v[i] * gmean(U[i].diagonal()), o['cap'] * W[i].square().mean(0).sqrt())
        def columns(i, M, damp):
            """How the results of the matrix matter: together, or each one alone"""
            if o['two']: V[i] = factor_even(M, damp); v[i] = V[i].diagonal()
            else: x = M.diagonal().rsqrt(); v[i] = x.clamp(max=float(x.median()) / o['floor'])
        for i, e in enumerate(es):
            A, ab, B, bb = a.expert(e); r, p, m = self.rows(e, False, o['rows']); start = R.t_start[r]; t = ~start; X = self.c[r].float(); y = X @ A + ab; many = float(m[t].sum()); use = float((p[t]**2 * m[t]).sum()) / R.answers[0]; one = max(many, 1)
            near = ((self.rank[:, e] >= TOP) & (self.rank[:, e] < 12) & R.t_learn & ~R.t_start).nonzero()[:, 0]; near = near[torch.randperm(len(near), generator=torch.Generator(dev).manual_seed(e), device=dev)[:6000]]; XN = self.c[near].float(); n = o['own'] * many, o['near'] * len(near), o['prior']; n1, n2, n3 = (x / sum(n) for x in n)
            MY = torch.zeros(2 * H, 2 * H, device=dev); sl = torch.zeros(2 * H, 2 * H, device=dev); la = torch.zeros(len(r), device=dev); lb = torch.zeros(len(r), device=dev); k = 0
            for s in range(S): g = self.g[s, r].float() * (self.gs[s, r] * p)[:, None]; dy = hidden_back(y, g @ B.T); la += dy.square().sum(1) / S; lb += g.square().sum(1) / S; MY += gram(dy[t], m[t]) / S / R.answers[0]
            del dy, g
            for z in (y[t][:4000], (XN @ A + ab)[:2000]): d = hidden_back(z, torch.ones(len(z), H, device=dev)); sl += gram(d); k += len(d)
            MY = (MY * many + sl / max(k, 1) * (B @ self.GG @ B.T)[UNIT][:, UNIT] * use * o['ownA']) / (many + o['ownA']); w, wb = self.weights(la, p, m, start, o), self.weights(lb, p, m, start, o); W[i] = A; columns(i, MY, o['vA'])
            steps(i, n1 * gram(X[t], w[t]) / one + n2 * gram(XN) / max(len(near), 1) + n3 * self.LA, X[start], w[start] * n1 / one); keep.append((r, p, m, w, wb, near, (n1 / one, n2, n3), use, many))
        qa, ka, ea = settle(W, U, c, bit, V, None if o['two'] else 1 / v, o['most'], o['zeros']); ca, abs_ = c, [None] * N; W = V = v = None; W, V, c, v = new(H, D), new(D, D) if o['two'] else None, new(D), new(D)
        for i, e in enumerate(es):
            A, ab, B, bb = a.expert(e); r, p, m, w, wb, near, (n1, n2, n3), use, many = keep[i]; ab2 = ab
            if o['refit'] and many > 50: X = self.c[r].float(); ca[i], ab2 = refit(X @ qa[i].float(), X @ A + ab, w, ca[i])
            abs_[i] = ab2; A2 = qa[i].float() * ca[i]; t = ~R.t_start[r]; M, C, G = 0, 0, 0
            for X, w in ((self.c[r[t]].float(), n1 * wb[t]), (self.c[near].float(), torch.full((len(near),), n2 / max(len(near), 1), device=dev)), (self.X, torch.full((len(self.X),), n3 / len(self.X), device=dev)), (self.c[r[~t]].float(), n1 * wb[~t])):
                h, h2 = hidden(X @ A + ab), hidden(X @ A2 + ab2); C = C + h2.T @ (((h - h2) @ B) * w[:, None])
                last = (h2, w); G = G + gram(h2, w)
                if X is self.X: M = G.clone()
            Q = G.double(); Q.diagonal().add_(o['second'] * M.diagonal().mean()); W[i] = B + torch.linalg.solve(Q, C.double()).float(); MG = sum(gram(self.g[s, r[t]].float() * (self.gs[s, r[t]] * p[t])[:, None], m[t]) for s in range(S)) / S / R.answers[0]
            columns(i, (MG * many + self.GG * use * o['ownB']) / (many + o['ownB']), o['vB']); steps(i, M, *last)
        qb, kb, eb = settle(W, U, c, bit, V, None if o['two'] else 1 / v, o['most'], o['zeros']); out = []
        for i, e in enumerate(es):
            A, ab, B, bb = a.expert(e); r, p, m, w, wb, near, _, use, many = keep[i]; ab2 = abs_[i]; t = ~R.t_start[r]; shift = 0
            if o['refit'] and many > 50: X = self.c[r].float(); c[i], bb = refit(hidden(X @ (qa[i].float() * ca[i]) + ab2) @ qb[i].float(), hidden(X @ A + ab) @ B + bb, wb, c[i])
            elif o['bias'] and many > 50: X, w = self.c[r[t]].float(), wb[t]; shift = ((hidden(X @ A + ab) @ B - hidden(X @ (qa[i].float() * ca[i]) + ab2) @ (qb[i].float() * c[i])) * w[:, None]).sum(0) / w.sum() * (many / (many + 300))
            out.append(dict(e=e, qa=qa[i], ka=ka[i], ca=ca[i], ab=ab2, qb=qb[i], kb=kb[i], cb=c[i], bb=bb + shift, harm=float(ea[i] + eb[i]) * .5e6, use=use))
        return out
    def judge(self, x):
        """What a rounded expert does in the test texts: harm in millionths by every row, by the mean of the texts, of the beginning; relative error"""
        e = x['e']; A, ab, B, bb = self.a.expert(e); r, p, _ = self.rows(e, True); start = self.R.t_start[r]; X = self.c[r].float(); n = self.R.answers[1]
        if not len(r): return dict(row=0., text=0., start=0., rel=0.)
        z = hidden(X @ A + ab) @ B + bb; d = (hidden(X @ (x['qa'].float() * x['ca']) + x['ab']) @ (x['qb'].float() * x['cb']) + x['bb'] - z) * p[:, None]; v = sum(((self.g[s, r].float() * d).sum(1) * self.gs[s, r]).square() for s in range(len(self.g))) / len(self.g) * .5e6 / n; q = d[~start]
        return dict(row=float(v[~start].sum()), text=float(((q @ self.GT) * q).sum()) * .5e6 / n, start=float(v[start].sum()), rel=float((d.square().sum() / (z * p[:, None]).square().sum()).sqrt()))
def bits(x): return size(x['ka']) * 8 / (2 * D * H), size(x['kb']) * 8 / (D * H), (size(x['ka']) + size(x['kb'])) * 8 / (3 * D * H)
def summary(res): y = lambda f: sum(f(x) for x in res); n = len(res); b = np.array([bits(x) for x in res]).mean(0); return f'bits A {b[0]:.3f} B {b[1]:.3f} all {b[2]:.3f}; harm: calculated {y(lambda x: x["harm"]):.0f}, test by row {y(lambda x: x["row"]):.0f}, text {y(lambda x: x["text"]):.0f}, start {y(lambda x: x["start"]):.0f}; relative error {np.average([x["rel"] for x in res], weights=[x["use"] + 1e-9 for x in res]):.3f}'
if __name__ == '__main__':
    # light.py LAYERS EXPERTS SIGMA "name=value,.." ..: tries several ways
    R = Rows(); f = Files(); layers = [int(x) for x in sys.argv[1].split(',')]; es = [int(x) for x in sys.argv[2].split(',')] if sys.argv[2] != 'all' else list(range(E)); total = {}
    for l in layers:
        b = Bench(Layer(f, l), R); log(f'layer {l}: {free():.1f} GB free')
        for spec in sys.argv[4:] or ['']:
            words = [w for w in spec.split(',') if w]; o = options([w for w in words if not w.startswith('s=')]); sg = float(next((w[2:] for w in words if w.startswith('s=')), sys.argv[3])); t = time.time(); res = []
            for i in range(0, len(es), o['batch']):
                for x in b.light(es[i:i + o['batch']], sg, o): x |= b.judge(x); res.append({k: x[k] for k in ('ka', 'kb', 'harm', 'use', 'row', 'text', 'start', 'rel')})
            total.setdefault(spec, []).extend(res); torch.cuda.synchronize(); log(f'{l:2d} [{spec}]', summary(res), f'{time.time() - t:.0f} s')
    for spec, res in total.items(): log(f'together [{spec}]', summary(res))
