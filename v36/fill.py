"""Puts the measured numbers into the documents of 3.6."""
import json, re, sys
S = '/private/tmp/claude-501/s/054643510231/scratchpad/'; T = S + 'big/neural/'
rows = {}
for name in 'qwen4', 'gptoss':
    for l in open(f'{S}t/raw/{name}.jsonl'):
        r = json.loads(l)
        if 'way' in r: rows.setdefault((name, r['way'], r['mode'], r['tokens']), []).append(r)  # a second run does not replace the first
get = lambda m, w, p, n: rows.get((m, w, p, n))
one = lambda *k: rows[k][0]
short = lambda x, it: (f'{x:.1f}' if x < 9.95 else f'{x:.0f}').replace('.', ',' if it else '.')
span = lambda v, it: v[0] if v[0] == v[-1] else f"{v[0]} {'a' if it else 'to'} {v[-1]}"
sec = lambda r, it=False: '–' if not r else span([short(x, it) for x in sorted(y['seconds'] for y in r)], it)
deg = lambda r: '–' if not r else span([f'{x:.0f}' for x in sorted(y['hottest'] for y in r)], False) + ' °C'
WAYS = (('neural', 'auto'), ('neural', 'full'), ('processor', 'auto'))
SIZES = 4096, 16384, 26600, 65536
num = lambda n, it: f'{n:,}'.replace(',', '.' if it else ',')
table = lambda it: '\n'.join('| ' + ' | '.join([num(n, it)] + [sec(get(m, *w, n), it) for m in ('qwen4', 'gptoss') for w in WAYS]) + ' |' for n in SIZES)
full = '\n'.join('| ' + ' | '.join([name, num(n, False)] + [x for w in WAYS for r in [get(m, *w, n)] for x in ('–' if not r else f"{sec(r)} s ({span([f'{n / x:.0f}' for x in sorted((y['seconds'] for y in r), reverse=True)], False)}/s)", deg(r))]) + ' |'
                 for m, name in (('qwen4', 'Qwen4 35B'), ('gptoss', 'gpt-oss 20B')) for n in SIZES)
q, p = one('qwen4', 'neural', 'auto', 26600), one('qwen4', 'processor', 'auto', 26600)
g, h = one('gptoss', 'neural', 'auto', 26600), one('gptoss', 'processor', 'auto', 26600)
rate = one('qwen4', 'neural', 'auto', 65536)
hundred = 100 * 540 / (65536 / rate['seconds'])  # 540 tokens on a page
more = json.load(open(S + 't/raw/more.json'))  # quality, the long conversation, the thoughts
fill = dict(QAUTO26=f"{q['seconds']:.0f}", QOLD26=f"{p['seconds']:.0f}", GAUTO26=f"{g['seconds']:.0f}", GOLD26=f"{h['seconds']:.0f}", TABLE=table(False), TABLEIT=table(True), RESULTS=full,
            PAGES100='two minutes' if 110 < hundred < 130 else 1 / 0, PAGES100IT='due minuti', JN=f"{q['joule']:,}", JP=f"{p['joule']:,}", TIMES='three', **more)
if __name__ == '__main__':
    for f in ('README.md', 'README.it.md', 'CHANGELOG.md', 'docs/results.md', 'docs/architecture.md', 'docs/server.md'):
        t = open(T + f).read(); u = re.sub(r'\{\{(\w+)\}\}', lambda m: fill[m.group(1)], t); open(T + f, 'w').write(u); assert '{{' not in u.replace('{{%', ''), f
    t = open(S + 'release36.md.in').read(); u = re.sub(r'\{\{(\w+)\}\}', lambda m: fill[m.group(1)], t); open(S + 'release36.md', 'w').write(u)
    print({k: v for k, v in fill.items() if len(v) < 60}); print(fill['TABLE']); print(full)
