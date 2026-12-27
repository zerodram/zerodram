"""Breaks the paragraphs that this version has changed again, if one of their lines is too long. Tables, code and headings stay."""
import re, subprocess, sys
T = '/private/tmp/claude-501/s/054643510231/scratchpad/big/neural/'
def wrap(words, width, first, rest):
    out, line = [], first
    for w in words:
        if len(line) > len(first if not out else rest) and len(line) + len(w) + 1 > width: out.append(line.rstrip()); line = rest
        line += w + ' '
    return out + [line.rstrip()]
for name, width in (('README.md', 148), ('README.it.md', 148), ('CHANGELOG.md', 160), ('docs/server.md', 160), ('docs/architecture.md', 160), ('docs/results.md', 180), ('docs/large.md', 140)):
    t = open(T + name).read().split('\n'); new = set()
    for h in re.findall(r'^@@ -\S+ \+(\d+)(?:,(\d+))? @@', subprocess.run(['git', '-C', T, 'diff', '-U0', name], capture_output=True, text=True).stdout, re.M): new |= set(range(int(h[0]) - 1, int(h[0]) - 1 + int(h[1] or 1)))
    out, i, code, n = [], 0, False, 0
    while i < len(t):
        if t[i].startswith('```'): code = not code
        if code or not t[i].strip() or t[i].startswith(('|', '#', '```', '    ', '<')): out.append(t[i]); i += 1; continue
        j = i + 1; m = re.match(r'(\s*)([*-] |\d+\. )?', t[i]); mark = m.group(2) or ''
        while j < len(t) and t[j].strip() and not re.match(r'\s*([*-] |\d+\. )|\||#|```|<', t[j]): j += 1
        p = t[i:j]
        if new & set(range(i, j)) and max(map(len, p)) > width:
            words = ' '.join(x.strip() for x in p)[len(mark):].split(' '); p = wrap(words, width, m.group(1) + mark, m.group(1) + ' ' * len(mark)); n += 1
        out += p; i = j
    if n: open(T + name, 'w').write('\n'.join(out)); print(name, n, 'paragraphs')
