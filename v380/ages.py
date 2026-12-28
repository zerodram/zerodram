"""ages.py FILE: from the ages of what is read again: how much memory a window of so many tokens needs (32 tokens or 4 of one layer), and how much must be read from the disk."""
import json, sys
for line in open(sys.argv[1]):
    if not line.startswith('MEGA '): continue
    j = json.loads(line[5:]); rows = j['rows']
    if not rows: continue
    print('phase', ['reading', 'writing'][j['phase']], 'layer-rows', int(rows), 'choose %.1f s, heads %.1f s' % (j['choose'], j['heads']))
    for g, size in (('32', 33280), ('4', 4160)):
        b = j[g]; ages = [2 ** ((i + .5) / 4) - 1 for i in range(100)]; total = sum(b)
        out = []
        for w in (16, 64, 256, 1024, 4096, 16384, 65536):
            held = sum(n * min(a, w) for n, a in zip(b, ages)) / rows # chunks of one layer that were used in the last w rows
            miss = sum(n for n, a in zip(b, ages) if a > w) / rows
            out.append('%d: %.0f MB, %.2f miss = %.2f MB/token' % (w, held * 10 * size / 1e6, miss * 10, miss * 10 * size / 1e6))
        print(' ', g, 'tokens: %.0f used per row and layer |' % (total / rows), ' | '.join(out))
