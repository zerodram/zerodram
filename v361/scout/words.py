"""Which tokens are common? Counts in the texts of macOS in several languages, only as numbers."""
import os, sys, plistlib, collections, subprocess, re, time, html, numpy as np
S = os.environ['S']; sys.path.insert(0, S + '/big/next/python')
import zerodram as zd
start = time.time(); L = dict(it=['it'], en=['en', 'en_US'], es=['es', 'es_419'], fr=['fr'], de=['de'], pt=['pt_BR', 'pt', 'pt_PT'], zh=['zh_CN', 'zh_Hans'], ja=['ja'], ru=['ru'], nl=['nl'], pl=['pl'], tr=['tr'])
text = {k: set() for k in L}
def walk(x, to):
    if isinstance(x, str):
        if len(x) > 12 and ' ' in x or len(x) > 5 and ord(x[0]) > 0x3000: to.add(re.sub(r'%\d*\$?[@a-z]+|\{[^}]*\}|<[^>]*>', '', x))
    elif isinstance(x, dict): [walk(v, to) for v in x.values()]
    elif isinstance(x, list): [walk(v, to) for v in x]
out = subprocess.run(['find', '/System/Library', '/Library/Documentation', '/System/Applications', '-name', '*.loctable', '-size', '+3k'], capture_output=True, text=True).stdout.split('\n')
for p in filter(None, out):
    try: d = plistlib.load(open(p, 'rb'))
    except Exception: continue
    for k, names in L.items():
        for n in names:
            if n in d: walk(d[n], text[k])
    if time.time() - start > 45: break
for k in L:
    for n in L[k]:
        for f in subprocess.run(['find', '/System/Library/CoreServices', '/System/Library/AssetsV2', '/Library/Documentation', '-path', f'*/{n}.lproj/*', '(', '-name', '*icense*.html', ')'], capture_output=True, text=True).stdout.split('\n'):
            if f:
                t = open(f, errors='ignore').read(); t = html.unescape(re.sub(r'<style.*?</style>|<[^>]+>', ' ', t, flags=re.S)); text[k] |= {re.sub(r'\s+', ' ', x) for x in t.split('\n') if len(x) > 40}
print({k: (len(v), sum(map(len, v)) // 1000) for k, v in text.items()}, round(time.time() - start), 's')
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 4, 1, int(5e9)); V = 248320
c = {}
for k, v in text.items():
    t = '\n'.join(sorted(v))[:3000000]; n = np.zeros(V, 'i8')
    for a in range(0, len(t), 100000): n += np.bincount(np.array(m.encode(t[a:a + 100000]), 'i8'), minlength=V)
    c[k] = n
np.savez('counts.npz', **c); print({k: int(v.sum()) for k, v in c.items()}, round(time.time() - start), 's')
