"""links.py TREE: every relative link of the guides leads to a file and to a heading that exist; tables have the same number of cells."""
import re, sys
from pathlib import Path
root = Path(sys.argv[1]).resolve()
def anchors(p):
    out, seen, code = set(), {}, False
    for line in p.read_text().split('\n'):
        if line.startswith('```'): code = not code
        m = None if code else re.match(r'#{1,6} (.*)', line)
        if m:
            t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', m[1]).replace('`', '').replace('*', '').strip().lower()
            a = re.sub(r'[^\w\- ]', '', t).replace(' ', '-')
            n = seen.get(a, 0); seen[a] = n + 1; out.add(a if not n else f'{a}-{n}')
        out.update(re.findall(r'<a (?:id|name)="([^"]+)"', line))
    return out
known, bad, count = {}, 0, 0
for p in sorted(root.rglob('*.md')):
    if '.git' in p.parts or 'node_modules' in p.parts: continue
    text = p.read_text(); code, cells = False, 0
    for i, line in enumerate(text.split('\n'), 1):
        if line.startswith('```'): code = not code
        if code: cells = 0; continue
        if line.startswith('|'):
            n = len(re.findall(r'(?<!\\)\|', re.sub(r'`[^`]*`', '', line)))
            if cells and n != cells: bad += 1; print(p.relative_to(root), i, 'cells', n, 'in place of', cells)
            cells = cells or n
        else: cells = 0
        for link in re.findall(r'\]\(([^)\s]+)\)', re.sub(r'`[^`]*`', '', line)):
            if re.match(r'[a-z]+:', link): continue
            count += 1; path, _, a = link.partition('#'); q = (p.parent / path).resolve() if path else p
            if not q.exists(): bad += 1; print(p.relative_to(root), i, 'no file', link); continue
            if a and q.suffix == '.md':
                if q not in known: known[q] = anchors(q)
                if a not in known[q]: bad += 1; print(p.relative_to(root), i, 'no heading', link)
print(count, 'links,', bad, 'bad')
