"""who.py: are the experts that code asks the ones that are light in the file?"""
import os, struct, sys, numpy as np
S = os.environ['S']; sys.path.insert(0, S + '/big/joint/python')
from zerodram.convert import HEADER
from zerodram.large import MORE
def uses(k): b = open(f'{S}/t/rel381/uses/{k}.zdram.uses', 'rb').read(); return struct.unpack_from('<d', b, 24)[0], np.frombuffer(b, '<f4', offset=32).reshape(24, 32).astype('d')
def sizes(p):
    f = open(p, 'rb'); top = f.read(4096); more = struct.unpack_from('<' + MORE, top, struct.calcsize(HEADER)); f.seek(more[8]); return np.frombuffer(f.read(768 * 16), [('at', '<i8'), ('bytes', '<u4'), ('check', '<u4')]).reshape(24, 32)
b = sizes(S + '/t/sieve/models/gpt-oss-20b-fast.zdram')['bytes'].astype('d'); exact = b > .99 * b.max(); print('exact experts', exact.sum(), 'light', (~exact).sum(), 'mean MB of the light ones', round(b[~exact].mean() / 1e6, 2))
bits = np.where(exact, 4.125, b * 8 / (3 * 2880 * 2880))  # about
(nc, c), (nt, t) = uses('code'), uses('talk'); print('tokens', nc, nt, 'uses per token and layer', round(c.sum() / nc / 24, 2), round(t.sum() / nt / 24, 2))
for name, u, n in ('code', c, nc), ('talk', t, nt):
    print(f'{name}: {100 * u[exact].sum() / u.sum():.1f}% of all uses go to exact experts, mean size {(u * b).sum() / u.sum() / 1e6:.2f} MB')
r = (c / nc + 1e-3) / (t / nt + 1e-3)
for lo, hi, text in (0, .33, 'mostly talk'), (.33, 1, 'more talk'), (1, 3, 'more code'), (3, 1e9, 'mostly code'):
    m = (r >= lo) & (r < hi); print(f'{text:12} {m.sum():4} experts, {100 * exact[m].mean():.0f}% exact, mean bits {bits[m].mean():.2f}, share of code uses {100 * c[m].sum() / c.sum():.0f}%, of talk uses {100 * t[m].sum() / t.sum():.0f}%')
for l in range(24): print(l, 'exact', exact[l].sum(), 'code uses in exact %.0f%%' % (100 * c[l][exact[l]].sum() / c[l].sum()), 'talk %.0f%%' % (100 * t[l][exact[l]].sum() / t[l].sum()), end=' | ' if l % 3 < 2 else '\n')
light = ~exact; order = np.argsort(-(c / nc * light).ravel()); s = (c / nc * light).ravel()[order]; print('light experts by their share in code: first 60', round(s[:60].sum() / s.sum(), 2), '120', round(s[:120].sum() / s.sum(), 2), '200', round(s[:200].sum() / s.sum(), 2), 'of', light.sum(), '| MB more for 60, 120, 200:', [round(float((12.95e6 - b.ravel()[order[:k]]).sum() / 1e9), 2) for k in (60, 120, 200)])
