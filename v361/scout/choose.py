import os, sys, glob, numpy as np
S = os.environ['S']; V = 248320; c = np.load('counts.npz'); z = np.load(S + '/t/dna/texts.npz')
tests = {k: z[k].ravel() for k in z.files}
for f in glob.glob('cal/t-a-*.i32') + glob.glob(S + '/t/mtpq/t-*.i32'): tests[os.path.basename(f)[2:-4]] = np.fromfile(f, 'i4')
def share(n): return n / n.sum()
prior = 1 / (np.arange(V) + 200.); prior[248044:] = 0; prior = share(prior)
def pick(n, w_it=.3, w_en=.3, w_o=.04, w_p=.3, special=True):
    s = w_p * prior + w_it * share(c['it']) + w_en * share(c['en']) + sum(w_o * share(c[k]) for k in c.files if k not in ('it', 'en'))
    if special: s[248044:248080] = 1
    return np.argsort(-s, kind='stable')[:n], s
def cover(ids):
    a = np.zeros(V, bool); a[ids] = 1; return {k: a[np.minimum(t, V - 1)].mean() for k, t in tests.items()}
def tell(name, ids):
    r = cover(ids); g = lambda *p: np.mean([v for k, v in r.items() if k.startswith(p)])
    print(f"{name:28} it {g('it'):.3f} en {g('en'):.3f} code {g('py', 'cpp'):.3f} answers it {g('foto', 'tabella', 'riassunto', 'a-storia', 'a-js', 'a-mail', 'a-chim'):.3f} en {g('story', 'code', 'a-math', 'a-plan'):.3f} | es fr de pt {g('es', 'fr', 'de', 'pt'):.3f} zh ja ko {g('zh', 'ja', 'ko'):.3f} others {g('ru', 'tr', 'pl', 'nl', 'el'):.3f}")
for n in (32768, 49152, 65536, 98304):
    tell(f'first {n}', np.arange(n))
    for kw in (dict(), dict(w_p=.6), dict(w_p=1.5), dict(w_o=.02)): tell(f'{n} {kw}', pick(n, **kw)[0])
