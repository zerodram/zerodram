"""Which words go into the small table. Tested on texts that were not counted."""
import os, sys, glob, numpy as np
S = os.environ['S']; HERE = S + '/t/again/'; V = 248320; P = S + '/t/pred/'; c = np.load(P + 'counts.npz'); z = np.load(S + '/t/dna/texts.npz'); own = np.load(HERE + 'soft.npz'); names, soft = own['names'].tolist(), own['soft']
kind = lambda n: 'it' if n.split('/')[1][0] in 'im' and n.startswith('own/') or n.split('/')[1] in ('a-storia', 'a-mail', 'a-chim', 'foto', 'tabella', 'riassunto') else 'code' if n.split('/')[1][0] == 'c' and n.startswith('own/') or n.split('/')[1] in ('code', 'a-js') else 'xx' if n.startswith('own/o') or n.startswith('cal/t-') else 'en'
kinds = [kind(n) for n in names]; share = lambda n: n / n.sum(); prior = 1 / (np.arange(V) + 200.); prior[248044:] = 0; prior = share(prior)
def pick(n, a=0., use=None, b=.6, wide=1., w_it=.3, w_en=.3, w_o=.04):
    s = b * prior + w_it * share(c['it']) + w_en * share(c['en']) + sum(w_o * share(c[k]) for k in c.files if k not in ('it', 'en')); s = s / s[:248044].sum()
    if a:
        parts = {}
        for i, k in enumerate(kinds):
            if use is None or use[i]: parts.setdefault(k, []).append(soft[i].astype('d') ** wide)
        o = sum(w * share(np.sum(parts[k], 0)) for k, w in (('it', .5), ('en', .2), ('code', .15), ('xx', .15)) if k in parts); s = (1 - a) * s + a * o
    s[248044:248080] = 1
    return np.argsort(-s, kind='stable')[:n], s
if __name__ == '__main__':
    rng = np.random.default_rng(0); fold = rng.integers(0, 4, len(names)); mine = [i for i, n in enumerate(names) if n.startswith('own/')]
    for n in (65536, 81920, 98304):
        for a, wide in ((0, 1), (.3, 1), (.5, 1), (.5, .5), (.7, 1), (.7, .5), (.9, 1), (.9, .5)):
            got = {}
            for q in range(4):
                use = fold != q; ids, _ = pick(n, a, use, wide=wide); has = np.zeros(V, bool); has[ids] = 1
                for i in np.flatnonzero(fold == q): got.setdefault(kinds[i] + (' texts' if names[i].startswith('cal/t-') else ''), []).append((float(soft[i][has].sum()), float(soft[i].sum())))
            print(n, 'own', a, 'power', wide, ' '.join(f'{k} {sum(x for x, _ in v) / sum(y for _, y in v):.4f}' for k, v in sorted(got.items())))
