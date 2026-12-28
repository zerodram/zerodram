"""show.py TAG [LAYER]: what run.py has written about every expert so far: the share of the words that use it, its bits, and the harm by the calculation and in the test texts"""
import json, os, sys
WORK = os.environ.get('WORK', '/content/w'); r = json.load(open(f'{WORK}/out/{sys.argv[1]}/experts.json')); layer = -1; last = 99; rows = []
for x in r:
    if x['e'] < last: layer += 1; rows.append([])
    last = x['e']; rows[-1].append(x)
for l, part in enumerate(rows):
    if len(sys.argv) > 2 and l != int(sys.argv[2]): continue
    part.sort(key=lambda x: -x['use'])
    print(l, 'sum: calculated %.0f, row %.0f, text %.0f' % tuple(sum(x[k] for x in part) for k in ('harm', 'row', 'text')))
    if len(sys.argv) > 2: print('\n'.join('%2d use %.4f %.2f MB%s harm %5.1f row %6.1f text %6.1f' % (x['e'], x['use'], x['bytes'] / 1e6, '*' if x['exact'] else ' ', x['harm'], x['row'], x['text']) for x in part))
