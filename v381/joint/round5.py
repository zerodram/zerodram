"""round5.py TAG PLAN.npy [LAYERS]: rounds the experts of gpt-oss-20b whose number in the plan [24, 32] is above zero: the size of the steps, relative to a column. Writes ex/TAG/L-E and ex/TAG/L.json"""
import json, time; from lib5 import *
tag, plan = sys.argv[1], np.load(sys.argv[2]); todo = [int(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else [l for l in range(L) if (plan[l] > 0).any()]; out = S + f'/t/joint/ex/{tag}/'; os.makedirs(out, exist_ok=True)
f = Exact(); HOT = float(os.environ.get('HOT', 70)); PRIOR, DAMP, NEAR, SECOND, POWER = 2000, .1, .3, .03, .25; t0 = time.time(); wait = 0
m = library().zd_open; m.restype = ctypes.c_void_p; H0 = m(SRC.encode(), 1, 0, ctypes.c_int64(int(1.5e9)))
def router(l):
    q = np.empty((1, 720, 32, 4), '<i2'); assert library().zd_unfold(ctypes.c_void_p(H0), l, 2, P(q)) == 0
    tree, unit, zero = struct.unpack('<q2f', os.pread(f.a, 16, f.h[23] + l * struct.calcsize(LAYER) + 32)); at = struct.unpack('<I', os.pread(f.a, 4, tree))[0] * 16; s = np.frombuffer(os.pread(f.a, 128, at - 128), '<f2').astype('d')
    return (q.transpose(1, 3, 0, 2).reshape(D, 32) * s[:32] * unit).astype('f'), (s[32:] * zero).astype('f')
for l in todo:
    if os.path.exists(out + f'{l}.json'): continue
    I = Inputs(l); n = len(I.c); some = I.c[:, ::97].astype('i8'); key = some @ np.random.default_rng(3).integers(1, 1 << 40, some.shape[1]); _, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    order = np.argsort(inv, kind='stable'); rank = np.empty(n, 'i8'); rank[order] = np.arange(n) - np.repeat(np.cumsum(cnt) - cnt, cnt); ok = rank < 3  # the common start of all chats counts three times, not two hundred times
    R, rb = router(l); score = np.concatenate([I.rows(np.arange(a, min(a + 8192, n))) @ R + rb for a in range(0, n, 8192)]); place = np.empty(score.shape, 'i1'); np.put_along_axis(place, np.argsort(-score, 1, kind='stable'), np.arange(32, dtype='i1')[None], 1)
    lay = np.flatnonzero(ok); XL = I.rows(lay[np.linspace(0, len(lay) - 1, 9000).astype(int)]); LA = moments(XL); XL = XL[::3]; info = {}
    for e in range(E):
        fine = float(plan[l, e])
        if fine <= 0: continue
        while heat() > HOT: time.sleep(3); wait += 3
        (A, ab), (B, bb) = f(l, e); r, share = I.of(e); k = ok[r]; r, share = r[k], share[k]; rng = np.random.default_rng(1000 * l + e)
        if len(r) > 9000: s = np.sort(rng.choice(len(r), 9000, False)); r, share = r[s], share[s]
        k = np.flatnonzero(ok & (place[:, e] >= 4) & (place[:, e] < 12)); k = k if len(k) < 6000 else np.sort(rng.choice(k, 6000, False)); X, XN = I.rows(r), I.rows(k); one = lambda x: np.ones((len(x), 1), 'f')
        sets = [(X, share[:, None]**POWER, float(len(X))), (XN, one(XN), NEAR * len(XN)), (XL, one(XL), float(PRIOR))]; al = sum(s[2] for s in sets)
        MA = sets[0][2] / al * moments(X, sets[0][1]) + sets[1][2] / al * moments(XN) + PRIOR / al * LA; qa, ka, ca = settle(A, factor(MA, DAMP), rms(A) * fine); A2 = qa * ca
        hs, gs = ([hidden(s[0] @ W + ab) for s in sets] for W in (A, A2)); M2 = sum(s[2] / al * moments(g, s[1]) for s, g in zip(sets, gs)); G = M2.astype('d'); G[np.diag_indices(H)] += SECOND * np.trace(G) / H
        C = sum(s[2] / al * ((g * s[1]).T @ (((h - g) @ B) * s[1])) / float((s[1]**2).sum()) for s, g, h in zip(sets, gs, hs)); B0 = B + np.linalg.solve(G, C.astype('d')).astype('f')
        qb, kb, cb = settle(B0, factor(M2, DAMP), rms(B) * fine); b = expert((qa, ka, ca, ab), (qb, kb, cb, bb), np.zeros(H), joint=True)
        s = rng.choice(len(X), min(len(X), 500), False); y = hs[0][s] @ B; d = gs[0][s] @ (qb * cb) - y; err = float(np.sqrt(((d * share[s, None])**2).sum() / ((y * share[s, None])**2).sum()))
        open(out + f'{l}-{e}', 'wb').write(b); info[e] = [len(b), len(b) * 8 / (3 * D * H), err, len(r)]
    json.dump(info, open(out + f'{l}.json', 'w')); x = np.array(list(info.values())); print(f'layer {l}: {len(info)} experts, {x[:, 1].mean():.2f} bits, {x[:, 0].sum() / 1e6:.0f} MB, error on its own texts {x[:, 2].mean():.3f}, {time.time() - t0:.0f} s (waited {wait}), {heat():.0f} °C', flush=True)
