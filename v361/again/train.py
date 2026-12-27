"""train.py OUT name=value ...: training on the texts of own/ and cal/, tested with test/ and with own texts that are held out."""
from learn import *
from concurrent.futures import ThreadPoolExecutor
o = dict(rate=1e-3, expert=1e-3, near=64., epochs=2, rows=900, depth=3, hold=0, seed=0, warm=10, most=10**9, end=.1, start='', table='', sets='own,cal', only='', later=0, test=0) | {k: type_(v) for k, v, type_ in ((*x.split('='), lambda v: v) for x in sys.argv[2:])}
o = {k: float(v) if k not in ('start', 'table', 'sets', 'only') else v for k, v in o.items()}
pool = ThreadPoolExecutor(int(os.environ.get('CREW', '4'))); start = time.time(); rng = np.random.default_rng(int(o['seed'])); V = np.memmap(HERE + 'vectors.f16', '<f2', 'r').reshape(-1, D)
P_ = o['table'] or S + '/t/pred/'; ids = np.load(P_ + 'ids.npy'); head = np.load(P_ + 'head.npy').astype('f4'); seat = np.full(len(V), -1, 'i4'); seat[ids] = np.arange(len(ids))
class Text: pass
def load(f):
    t = Text(); t.name = os.path.basename(f)[2:-4]; d = os.path.dirname(f); k = t.k = np.fromfile(f, 'i4'); t.P = len(np.fromfile(f'{d}/p-{t.name}.i32', 'i4')); t.a = max(0, t.P - 1 - TRAIL); t.T = len(k)
    t.H = np.memmap(f'{d}/s-{t.name}.f16', '<f2', 'r').reshape(-1, B, D); z = np.load(f'{d}/best-{t.name}.npz'); t.ids, t.score = z['ids'], z['score']; return t
def folder(x): return [load(f) for f in sorted(glob.glob(f'{HERE}{x}/t-*.i32')) if os.path.exists(f.replace('/t-', '/best-').replace('.i32', '.npz'))]
tests, train = folder('test'), sum((folder(x) for x in o['sets'].split(',')), [])
import re
if o['only']: train = [t for t in train if re.match(o['only'], t.name)]
if o['hold']:
    x = [t for t in train if '/own/' in t.H.filename]; held = {x[i].name for i in np.random.default_rng(5).permutation(len(x))[:int(o['hold'])]}; more = [t for t in train if t.name in held]; train = [t for t in train if t.name not in held]
else: more = []
print(len(train), 'texts', sum(t.T - t.P for t in train), 'tokens; tests', len(tests), len(more), round(time.time() - start, 1), 's', flush=True)
L = Learner(saved=o['start'] or None); kap = L.kappa; print('weights', round(time.time() - start, 1), 's', flush=True)

def goal(t, at):
    """The model's chances for the token after place `at`: seats in the small table, chances with temperature .6 and 1, the share in the table."""
    s = seat[t.ids[at]]; c = t.score[at]; out = []
    for T in (.6, 1.):
        p = np.exp((c - c.max(1, keepdims=True)) / T); p /= p.sum(1, keepdims=True); p[s < 0] = 0; w = p.sum(1); out += [p / np.maximum(w, 1e-9)[:, None], w]
    return np.maximum(s, 0), out

def judge(y, s, out, weight, need):
    """Guesses, their gradient, the loss."""
    x = y * kap; g = np.zeros_like(x); best = np.empty(len(x), 'i4'); loss = 0.; p6, w6, p1, w1 = out
    for a in range(0, len(x), 256):
        b = slice(a, a + 256); z = x[b] @ head.T; top = z.max(1, keepdims=True); best[b] = z.argmax(1)
        if not need: continue
        z -= top; cols = np.flatnonzero((z > -10).any(0)); zc = z[:, cols]; back_ = np.zeros(len(head), 'i4'); back_[cols] = np.arange(len(cols)); r = np.arange(len(z))[:, None]; gz = np.zeros_like(zc); si = back_[s[b]]
        for T, p, w, share in ((.6, p6[b], w6[b], 1.), (1., p1[b], w1[b], .5)):
            q = np.exp(zc / T); q /= q.sum(1, keepdims=True); f = (weight[b] * w * share)[:, None]; gz += q * (f / T); np.add.at(gz, (r, si), -p * f / T)
            if T == .6: loss += float((f[:, 0] * (p * (np.log(p + 1e-9) - np.log(q[r, si] + 1e-9))).sum(1)).sum())
        g[b] = gz @ head[cols]
    return best, g * kap, loss

def batch(texts, learn=None, rate=0., weights=(1., .6, .4)):
    """One pass over some texts, with the later guesses of a line. Returns per depth: tried, right, the model's chance of the guess."""
    parts, H, X, at = [], [], [], 0
    for t in texts: n = t.T - 1 - t.a; parts.append(slice(at, at + n)); at += n; H.append(np.asarray(t.H[t.a:t.T - 1]).astype('f4')); X.append(t.k[t.a + 1:t.T])
    H, tok = np.concatenate(H), np.concatenate(X); rows = [np.arange(p.stop - p.start) for p in parts]; past = None; stat = np.zeros((int(o['depth']), 4)); lines = [[] for _ in texts]
    for depth in range(int(o['depth'])):
        y, h, now, tape = L.forward(H, np.asarray(V[tok]).astype('f4'), parts, depth, past)
        s, c, w, true = [], [], [], []
        for t, r in zip(texts, rows):
            place = t.a + r + 1 + depth; x, out = goal(t, place); s.append(x); c.append(out); w.append((t.a + r >= t.P - 1).astype('f4')); true.append(np.where(place + 1 < t.T, t.k[np.minimum(place + 1, t.T - 1)], -1))
        s, w, true = np.concatenate(s), np.concatenate(w), np.concatenate(true); out = [np.concatenate(x) for x in zip(*c)]
        best, g, loss = judge(y, s, out, w, True); right = (ids[best] == true) & (w > 0); known = (true >= 0) & (w > 0); chance = np.where(s == best[:, None], out[0], 0).max(1) * out[1]
        stat[depth] = known.sum(), right.sum(), (chance * w).sum(), loss
        if learn is not None: L.backward(tape, parts, g * weights[depth], learn, rate)
        if depth + 1 == int(o['depth']): break
        keep, new, a, past2 = [], [], 0, []
        for i, (t, p) in enumerate(zip(texts, parts)):
            r = rows[i]; ok = right[p] & (t.a + r + 2 + depth < t.T); j = np.flatnonzero(ok); kk = now[i]
            if past is None: past2.append((kk[0], kk[1], r[j], []))
            else: past2.append((past[i][0], past[i][1], r[j], [(x[j], z[j]) for x, z in past[i][3] + [kk]]))
            rows[i] = r[j]; keep.append(p.start + j); new.append(slice(a, a + len(j))); a += len(j)
        past, parts = past2, new; j = np.concatenate(keep)
        if len(j) < 4: break
        H = h[j]; tok = np.concatenate([t.k[t.a + r + 2 + depth] for t, r in zip(texts, rows)])
    return stat

def show(name, texts):
    if not texts: return 0
    x = np.array(list(pool.map(lambda t: batch([t]), texts))); s = x.sum(0); r, e = s[:, 1] / np.maximum(s[:, 0], 1), s[:, 2] / np.maximum(s[:, 0], 1); chain = lambda z: sum(np.prod(z[:i + 1]) for i in range(len(z)))
    print(f'   {name}: right {" ".join(f"{v:.4f}" for v in r)}, the model\'s chance {" ".join(f"{v:.4f}" for v in e)}, together {chain(r):.3f} / {chain(e):.3f}, loss {" ".join(f"{v:.3f}" for v in s[:, 3] / np.maximum(s[:, 0], 1))}; {" ".join(f"{t.name[:7]} {v:.3f}" for t, v in zip(texts, x[:, 0, 1] / np.maximum(x[:, 0, 0], 1)))}'[:900], flush=True); return chain(e)
if __name__ == '__main__':
    show('before, five answers', tests), show('held out', more); adam = Adam(L.W, L.first); step = 0; print(round(time.time() - start, 1), 's', flush=True)
    order = [rng.permutation(len(train)) for _ in range(int(np.ceil(o['epochs'])))]; plan = []
    mine = lambda t: '/own/' in t.H.filename or t.name.startswith('a-')
    for j, x in enumerate(order):
        if o['later'] and j: x = [i for i in x if mine(train[i])]  # the later rounds only with the model's own answers
        group, n = [], 0
        for i in x:
            group.append(train[i]); n += train[i].T - train[i].a
            if n >= o['rows']: plan.append(group); group, n = [], 0
        if group: plan.append(group)
        plan.append(None)
    steps = sum(g is not None for g in plan); steps = min(steps, int(o['most'])); sums = np.zeros((int(o['depth']), 4))
    for group in plan:
        if group is None or step >= steps:
            if sums[0, 0]: print(f'step {step} of {steps}, training: right {np.round(sums[:, 1] / np.maximum(sums[:, 0], 1), 4)}, loss {np.round(sums[:, 3] / np.maximum(sums[:, 0], 1), 3)}, {time.time() - start:.0f} s', os.popen(S + '/temp').read().strip(), flush=True); show('five answers', tests); show('held out', more)
            sums[:] = 0
            if step >= steps: break
            continue
        rate = min(1, (step + 1) / o['warm']) * (o['end'] + (1 - o['end']) * .5 * (1 + np.cos(np.pi * step / steps))); G_all = L.zero(); s = sum(pool.map(lambda t: batch([t], G_all, o['expert'] * rate), group)); L.experts(o['expert'] * rate, o['near']); sums += s; n = max(s[0, 0], 1)
        adam(L.W, {k: g / n for k, g in G_all.items()}, o['rate'] * rate); step += 1
        if os.path.exists(HERE + 'halt'): break
    if sys.argv[1] != '-': L.save(HERE + sys.argv[1]); print('saved', round(time.time() - start, 1), 's')
