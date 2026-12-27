"""Finite differences against the gradients, for a first and a later guess."""
from learn import *
sys.path[:0] = [S + '/t/pred']; from data import *
t0 = time.time(); L = Learner(); print('loaded', round(time.time() - t0, 1), 's')
H, V, k, P = text(*ANSWERS[0]); H, V = H[60:110].astype('d'), V[60:110].astype('d')
for k_ in L.W: L.W[k_] = L.W[k_].astype('d')
M, D_ = L.M, L.D
class Wide:
    def __init__(s, x): s.x, s.c = x, {}
    def __getitem__(s, e):
        if e not in s.c: s.c[e] = s.x[e].astype('d')
        return s.c[e]
L.M, L.D = Wide(M), Wide(D_)
way = L.n.route; fixed = {}
def held(y, least=0):
    key = len(y); 
    if key not in fixed: fixed[key] = np.argsort(-y[:, :E - 1], 1, 'stable')[:, :TOP]
    i = fixed[key]; q = np.take_along_axis(y, i, 1); q = np.exp(q - q.max(1, keepdims=True)); q /= q.sum(1, keepdims=True); return np.concatenate([i, np.full((len(y), 1), E - 1)], 1), np.concatenate([q, sig(y[:, E - 1:E])], 1)
L.n.route = held; rng = np.random.default_rng(0); parts = [slice(0, 20), slice(20, 50)]
R = rng.normal(size=(50, D)); y, h, now, t = L.forward(H, V, parts); G0 = L.zero(); L.backward(t, parts, R, G0)
rows = [np.array([3, 5, 9, 12]), np.array([0, 7, 28])]; pick = np.concatenate([rows[0], 20 + rows[1]]); H1, V1 = h[pick], V[(pick + 1) % 50]; past = [(b, v, r, []) for (b, v), r in zip(now, rows)]; parts1 = [slice(0, 4), slice(4, 7)]
R1 = rng.normal(size=(7, D)); y1, h1, now1, t1 = L.forward(H1, V1, parts1, 1, past); G1 = L.zero(); L.backward(t1, parts1, R1, G1)
past2 = [(b, v, r, [n1]) for (b, v), r, n1 in zip(now, rows, now1)]; y2, h2, now2, t2 = L.forward(h1, V1, parts1, 2, past2); G2 = L.zero(); L.backward(t2, parts1, R1, G2)
for name in L.W:
    d = rng.normal(size=L.W[name].shape) * np.sqrt((L.W[name] ** 2).mean()) * 1e-5; out = []
    for sign in (1, -1):
        keep = L.W[name]; L.W[name] = keep + sign * d; out.append(((L.forward(H, V, parts)[0] * R).sum(), (L.forward(H1, V1, parts1, 1, past)[0] * R1).sum(), (L.forward(h1, V1, parts1, 2, past2)[0] * R1).sum())); L.W[name] = keep
    m = (np.array(out[0]) - np.array(out[1])) / 2; g = np.array([(x[name] * d).sum() for x in (G0, G1, G2)]); print(name, 'measured', m.round(6), 'gradient', g.round(6), 'off', np.abs(m / g - 1).round(5))
