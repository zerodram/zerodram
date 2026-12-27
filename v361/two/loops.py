import re, sys
from collections import Counter
s = open(sys.argv[1]).read().split('\n'); blocks = []; cur = []; label = ''; fn = ''
for l in s:
    m = re.match(r'^(__Z\S*|LBB\S*):', l)
    if m:
        blocks.append((fn, label, cur)); cur = []; label = m.group(1)
        if label.startswith('__Z'): fn = label
    elif l.startswith('\t') and not l.strip().startswith(('.', ';')): cur.append(l.strip().split(';')[0].strip())
blocks.append((fn, label, cur))
for fn, label, b in blocks:
    c = Counter(x.split()[0] for x in b); n = c.get('sdot.4s', 0)
    if n in (8, 16) and c.get('eor3.16b', 0) >= 1:
        simd = sum(1 for x in b if re.search(r'\bv\d|\bq\d', x)); st = sum(1 for x in b if '[sp' in x or '[x29' in x)
        print(fn[-60:-20], label, 'all', len(b), 'simd', simd, 'sdot', n, 'mov', c.get('mov.16b', 0), 'stack', st, {k: v for k, v in c.items() if k not in ('sdot.4s', 'mov.16b')} if len(sys.argv) > 2 else '')
