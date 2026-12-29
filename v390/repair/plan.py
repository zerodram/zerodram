"""plan.py ALL.npz: which lighter experts become exact, so that no kind of text asks lighter ones too often. Prints the size for several shares, and writes v2/pick-SHARE.npy"""
import os, struct, sys, numpy as np
S = os.environ['S']; D = S + '/t/v2/uses/'; d = np.load(sys.argv[1]); size, big = d['old']['bytes'].astype('d'), d['new']['bytes'].astype('d'); light = np.zeros(768, bool); light[d['light']] = True; kinds = sorted(x[:-11] for x in os.listdir(D) if x.endswith('.zdram.uses')); U = {}
for k in kinds: b = open(f'{D}{k}.zdram.uses', 'rb').read(); u = np.frombuffer(b, '<f4', offset=32).astype('d'); U[k] = u / u.sum(); print(f'{k:10} {struct.unpack_from("<d", b, 24)[0]:6.0f} words, {100 * U[k][light].sum():.1f}% of its uses go to lighter experts')
M = np.array([U[k] for k in kinds]); base = 819384320  # what is not an expert
for share in (.15, .1, .07, .05, .03):
    on = np.zeros(768, bool); over = lambda: M[:, light & ~on].sum(1) - share
    while (o := over()).max() > 0:  # the expert that takes the most from the kinds that are above the share
        gain = (np.minimum(M, np.maximum(o, 0)[:, None])).sum(0) * (light & ~on); on[gain.argmax()] = True
    for i in sorted(np.flatnonzero(on), key=lambda i: M[:, i].sum()):  # which of them were not needed after all?
        on[i] = False
        if over().max() > 0: on[i] = True
    e = np.where(on, big, size); np.save(f'{S}/t/v2/pick-{int(100 * share):02d}.npy', np.flatnonzero(on)); print(f'at most {100 * share:.0f}%: {on.sum()} more exact, {(~light | on).sum()} in all, {(base + e.sum()) / 1e9:.2f} GB |', ' '.join(f'{k} {100 * M[j, light & ~on].sum():.0f}%' for j, k in enumerate(kinds)))
