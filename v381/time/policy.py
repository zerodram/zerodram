import os, sys, numpy as np, time
S = os.environ['S']; T = np.fromfile(S + '/t/gap/trace.bin', 'u1').reshape(-1, 10); u = np.fromfile(S + '/t/gap/usual.bin', 'f4').reshape(-1, 2).reshape(40, 257, 2)[:, :256]; prior = u[..., 0].ravel().astype('f8'); size = u[..., 1].ravel().astype('f8')
layer = T[:, 0].astype(int); start = np.flatnonzero(layer == layer.min()); print(len(T), 'records', len(start), 'passes', 'prior sum per layer', prior.reshape(40, 256).sum(1)[:3])
ids = (layer[:, None] * 256 + T[:, 1:9]); ok = (T[:, 9:10] >> np.arange(8) & 1) == 0
passes = np.cumsum(layer == layer.min()) - 1; seq = ids[ok]; when = np.repeat(passes, ok.sum(1)); P = passes[-1] + 1; print(len(seq), 'uses', size.sum() / 1e9, 'GB of experts')
nxt = np.full(len(seq), 1 << 40); last = np.full(10240, 1 << 40)
for i in range(len(seq) - 1, -1, -1): nxt[i] = last[seq[i]]; last[seq[i]] = i
first = last.copy(); room = float(os.environ.get('ROOM', 5.72e9)); warm = P // 4
def run(kind, H=0, w=0):
    have = np.zeros(10240, bool); order = np.argsort(-prior / size); c = np.cumsum(size[order]); have[order[c <= room]] = True; used = size[have].sum(); score = np.zeros(10240); nu = first.astype('f8').copy(); miss = 0; cold = 0; seen = np.zeros(10240, bool); byte = 0
    for i in range(len(seq)):
        e = seq[i]; t = when[i]; nu[e] = nxt[i]
        if kind == 'lru': score[e] = i
        elif kind == 'lfu': score[e] += 2. ** ((t - P) / H)
        if not have[e]:
            if t >= warm: miss += 1; byte += size[e]
            used += size[e]; have[e] = True
            while used > room:
                k = np.flatnonzero(have)
                if kind == 'min': v = -nu[k]
                elif kind == 'lru': v = score[k]
                else: v = score[k] * 2. ** ((P - t) / H) / H + w * prior[k]
                v = np.where(k == e, 1e300, v); j = k[np.argmin(v)]; have[j] = False; used -= size[j]
    return miss / (P - warm)
t0 = time.time()
print(f'perfect: {run("min"):.2f} per word'); print(f'last used: {run("lru"):.2f}', time.time() - t0, flush=True)
for H in (8, 16, 32, 64, 128, 256): print(f'half life {H:4d}:', ' '.join(f'w={w}: {run("lfu", H, w):5.2f}' for w in (0, .25, 1, 4)), flush=True)
