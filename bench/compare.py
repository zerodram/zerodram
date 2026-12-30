"""The chart at the top of the README: how fast several programs answer, and how much memory they take. From the results of rivals.py.

    compare.py RESULT.jsonl ... OUT      writes OUT-light.svg and OUT-dark.svg

If a program was measured several times all of its answers count together. The numbers are medians."""
import json
import statistics
import sys
from html import escape

# The rows of the chart: a title, then (name in the results, who, what).
GROUPS = [('gpt-oss 20B', [('ZeroDRAM, gpt-oss 20B fast', 'ZeroDRAM', 'our file'),
                           ('ZeroDRAM, GGUF', 'ZeroDRAM', 'the same GGUF file'),
                           ('llama.cpp', 'llama.cpp', 'GGUF file'),
                           ('MLX', 'MLX', ''),
                           ('Ollama', 'Ollama', 'GGUF file'),
                           ('ZeroDRAM, gpt-oss 20B fast, 6 GB', 'ZeroDRAM', 'limit of 6 GB'),
                           ('llama.cpp, cache of 3 GB for experts', 'llama.cpp', 'cache for experts')]),
          ('Qwen4 35B', [('ZeroDRAM, Qwen4 35B', 'ZeroDRAM', 'our file'),
                         ('llama.cpp, Qwen4 35B', 'llama.cpp', 'UD-IQ2_XXS'),
                         ('ZeroDRAM, Qwen4 35B, 4 GB', 'ZeroDRAM', 'limit of 4 GB'),
                         ('llama.cpp, Qwen4 35B, cache of 3 GB for experts', 'llama.cpp', 'cache for experts')])]
COLORS = dict(light=dict(text='#191919', quiet='#666666', ours='#257de0', others='#c4c4c4'),
              dark=dict(text='#efefef', quiet='#9c9c9c', ours='#338ced', others='#565656'))
WIDTH, TOP, ROW, BAR, HEAD = 760, 92, 27, 17, 34
SPEED, MEMORY = (236, 218), (532, 160)  # where the bars of a column begin, and how long the longest one is


def bar(x, y, width, color):
    r = min(4, width / 2)
    return (f'<path fill="{color}" d="M{x} {y}h{width - r:.1f}a{r:.1f} {r:.1f} 0 0 1 {r:.1f} {r:.1f}v{BAR - 2 * r:.1f}'
            f'a{r:.1f} {r:.1f} 0 0 1 -{r:.1f} {r:.1f}h-{width - r:.1f}z"/>')


def draw(groups, colors):
    rows = [r for _, group in groups for r in group]
    height = TOP + ROW * len(rows) + HEAD * len(groups) - 4
    fast, much = max(r[2] for r in rows), max(r[3] for r in rows)
    short = lambda v: f'{v:.0f}' if v >= 10 else f'{v:.1f}'
    said = '; '.join(f'{title}, {who}{", " * bool(what)}{what}: {short(v)} tokens per second, {m:.1f} GB' for title, group in groups for who, what, v, m in group)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" '
           'font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" '
           f'font-size="13" fill="{colors["text"]}">', f'<title>{escape(said)}</title>',
           '<text x="16" y="28" font-size="16" font-weight="600">Faster, with less memory</text>',
           f'<text x="16" y="49" fill="{colors["quiet"]}">Six short answers on a MacBook Air with an M4, 16 GB and no fan. Medians.</text>']
    for (x, _), name, how in (SPEED, 'Tokens per second', 'longer is better'), (MEMORY, 'Memory taken, GB', 'shorter is better'):
        out.append(f'<text x="{x}" y="{TOP - 12}"><tspan font-weight="600">{name}</tspan><tspan fill="{colors["quiet"]}">  {how}</tspan></text>')
    y = TOP
    for title, group in groups:
        out.append(f'<text x="16" y="{y + 20}" font-weight="600" font-size="14">{escape(title)}</text>')
        y += HEAD
        for who, what, v, m in group:
            middle, ours = y + BAR / 2 + 4.5, who == 'ZeroDRAM'
            weight, color = ' font-weight="600"' * ours, colors['ours' if ours else 'others']
            out.append(f'<text x="16" y="{middle}"><tspan{weight}>{who}</tspan><tspan fill="{colors["quiet"]}">  {escape(what)}</tspan></text>')
            for (x, longest), value, most, text in (SPEED, v, fast, short(v)), (MEMORY, m, much, f'{m:.1f}'):
                w = max(3, longest * value / most)
                out += [bar(x, y, w, color), f'<text x="{x + w + 8:.1f}" y="{middle}"{weight}>{text}</text>']
            y += ROW
    return '\n'.join(out + ['</svg>', ''])


def main(files, out):
    found = {}
    for name in files:
        with open(name) as f:
            for row in map(json.loads, f):
                if row.get('rate') and row.get('taken'):
                    rates, taken = found.setdefault(row['name'], ([], []))
                    rates.extend(row['rates'])
                    taken.append(row['taken'] / 1e9)
    middle = lambda name, i: statistics.median(found[name][i])
    groups = [(title, [(who, what, middle(name, 0), middle(name, 1)) for name, who, what in group if name in found]) for title, group in GROUPS]
    groups = [x for x in groups if x[1]]
    for mode, colors in COLORS.items():
        with open(f'{out}-{mode}.svg', 'w') as f:
            f.write(draw(groups, colors))
    return groups


if __name__ == '__main__':
    main(sys.argv[1:-1], sys.argv[-1])
