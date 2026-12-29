"""gguf.py REPO [PART OF A FILE NAME ..]: which type every tensor of a public GGUF file has. Reads only the first megabytes of each file"""
import collections, json, re, struct, sys, urllib.request
BITS = {0: ('F32', 32), 1: ('F16', 16), 2: ('Q4_0', 4.5), 8: ('Q8_0', 8.5), 10: ('Q2_K', 2.625), 11: ('Q3_K', 3.4375), 12: ('Q4_K', 4.5), 13: ('Q5_K', 5.5), 14: ('Q6_K', 6.5625), 16: ('IQ2_XXS', 2.0625), 17: ('IQ2_XS', 2.3125),
        18: ('IQ3_XXS', 3.0625), 19: ('IQ1_S', 1.5625), 20: ('IQ4_NL', 4.5), 21: ('IQ3_S', 3.4375), 22: ('IQ2_S', 2.5625), 23: ('IQ4_XS', 4.25), 24: ('I8', 8), 26: ('I32', 32), 29: ('IQ1_M', 1.75), 30: ('BF16', 16), 34: ('TQ1_0', 1.6875), 35: ('TQ2_0', 2.0625)}
def get(url, a=None, b=None):
    r = urllib.request.Request(url, headers={'User-Agent': 'LocalAssistant/1.0', **({'Range': f'bytes={a}-{b}'} if b else {})}); return urllib.request.urlopen(r, timeout=120).read()
def head(url):
    n = 1 << 25
    while True:
        d = get(url, 0, n - 1)
        try: return parse(d)
        except (struct.error, IndexError): n *= 2; assert n < 1 << 29
def parse(d):
    p = 0
    def u(f):
        nonlocal p
        v = struct.unpack_from('<' + f, d, p); p += struct.calcsize('<' + f); return v[0]
    def s():
        nonlocal p
        n = u('Q'); v = d[p:p + n]; p += n
        if len(v) < n: raise IndexError
        return v.decode('utf8', 'replace')
    def value(t):
        nonlocal p
        if t == 8: return s()
        if t == 9:
            k, n = u('I'), u('Q'); out = [value(k) for _ in range(n)]; return out if n < 200 else f'[{n}]'
        return u('BbHhIif?_xQqd'[t]) if t != 7 else u('?')
    assert d[:4] == b'GGUF'; p = 4; u('I'); tensors, keys = u('Q'), u('Q'); meta = {}
    for _ in range(keys): k = s(); meta[k] = value(u('I'))
    out = []
    for _ in range(tensors):
        name, dims = s(), [u('Q') for _ in range(u('I'))]; t = u('I'); u('Q'); out.append((name, dims, t))
    return meta, out
repo, want = sys.argv[1], sys.argv[2:]; files = json.loads(get(f'https://huggingface.co/api/models/{repo}/tree/main?recursive=true'))
for f in files:
    if not f['path'].endswith('.gguf') or want and not any(w in f['path'] for w in want): continue
    try: meta, T = head(f'https://huggingface.co/{repo}/resolve/main/{f["path"]}')
    except Exception as e: print(f['path'], f['size'], repr(e)[:200]); continue
    print('==', f['path'], round(f['size'] / 1e9, 2), 'GB', len(T), 'tensors'); g = collections.defaultdict(collections.Counter); size = collections.Counter(); many = collections.Counter()
    for name, dims, t in T:
        k = re.sub(r'\d+', 'N', name); n = 1
        for x in dims: n *= x
        kind, bits = BITS.get(t, (str(t), 0)); g[k][kind] += 1; size[k] += n * bits / 8; many[k] += n
    for k in sorted(size, key=size.get, reverse=True)[:26]: print(f'{size[k] / 1e6:9.1f} MB {8 * size[k] / many[k]:6.2f} bits {many[k] / 1e6:9.1f} M  {k}  {dict(g[k])}')
