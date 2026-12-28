"""Drawings of our own with questions that have one short right answer. draw.py makes the pictures and quiz.json"""
import json, math, os, subprocess
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.environ['S'] + '/t/eye/quiz'); W = 560; items = []; pics = {}
def svg(name, body, w=W, h=W): pics[name] = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{W}" viewBox="0 0 {W} {W}" font-family="Helvetica"><rect width="{W}" height="{W}" fill="white"/>{body}</svg>'
def ask(name, q, a): items.append((name, q, a))
line = lambda x, y, u, v, w=4, c='black': f'<line x1="{x:.0f}" y1="{y:.0f}" x2="{u:.0f}" y2="{v:.0f}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>'
text = lambda x, y, s, size=34, a='middle', c='black': f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" text-anchor="{a}" fill="{c}">{s}</text>'
circle = lambda x, y, r, c, more='': f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{c}" {more}/>'
L = 74 # a bond
def double(x, y, u, v, side=1, short=.16, gap=13):
    dx, dy = u - x, v - y; n = math.hypot(dx, dy); px, py = -dy / n * gap * side, dx / n * gap * side
    return line(x, y, u, v) + line(x + dx * short + px, y + dy * short + py, u - dx * short + px, v - dy * short + py)
def ring(cx, cy, aromatic, n=6, r=L):
    p = [(cx + r * math.sin(2 * math.pi * i / n), cy - r * math.cos(2 * math.pi * i / n)) for i in range(n)]
    return p, ''.join(double(*p[i], *p[(i + 1) % n]) if aromatic and i % 2 == 0 else line(*p[i], *p[(i + 1) % n]) for i in range(n))
def out(p, c, k, label, sub='', off=(0, 0)): # a group at corner k of a ring around c
    x, y = p[k]; dx, dy = x - c[0], y - c[1]; n = math.hypot(dx, dy); u, v = x + dx / n * L * .8, y + dy / n * L * .8; s = line(x, y, u, v)
    if not label: return s
    a = 'middle' if abs(dx) < 5 else 'start' if dx > 0 else 'end'; tx, ty = u + (0 if abs(dx) < 5 else 6 if dx > 0 else -6), v + (-8 if dy < -5 and abs(dx) < 5 else 30 if abs(dx) < 5 else 12)
    return s + f'<text x="{tx:.0f}" y="{ty:.0f}" font-size="34" text-anchor="{a}">{label}' + (f'<tspan font-size="23" dy="9">{sub}</tspan>' if sub else '') + '</text>'
C = (280, 290); Q = 'Quale molecola è disegnata? Rispondi solo con il nome.'
p, s = ring(*C, True); svg('phenol', s + out(p, C, 0, 'OH')); ask('phenol', Q, 'Fenolo')
svg('nitrophenol', s + out(p, C, 0, 'OH') + out(p, C, 3, 'NO', '2')); ask('nitrophenol', Q, '4-nitrofenolo'); ask('nitrophenol', "Oltre al gruppo OH, quale gruppo è legato all'anello? Rispondi con una sola parola.", 'Nitro')
svg('toluene', s + out(p, C, 0, '')); ask('toluene', Q, 'Toluene')
svg('aniline', s + out(p, C, 0, 'NH', '2')); ask('aniline', Q, 'Anilina')
svg('xylene', s + out(p, C, 0, '') + out(p, C, 3, '')); ask('xylene', Q, 'p-xilene')
svg('benzoic', s + line(*p[0], p[0][0], p[0][1] - 60) + double(p[0][0], p[0][1] - 60, p[0][0] - 52, p[0][1] - 90, 1, 0) + line(p[0][0], p[0][1] - 60, p[0][0] + 52, p[0][1] - 90) + text(p[0][0] - 70, p[0][1] - 90, 'O') + text(p[0][0] + 84, p[0][1] - 88, 'OH')); ask('benzoic', Q, 'Acido benzoico')
p, s = ring(*C, False); svg('cyclohexane', s); ask('cyclohexane', Q, 'Cicloesano'); svg('cyclohexanol', s + out(p, C, 0, 'OH')); ask('cyclohexanol', Q, 'Cicloesanolo')
p, s = ring(*C, True); svg('benzene', s); ask('benzene', Q, 'Benzene'); ask('benzene', 'Quanti doppi legami ci sono nel disegno? Rispondi solo con un numero.', '3')
p, s = ring(*C, False, 5); svg('cyclopentane', s); ask('cyclopentane', Q, 'Ciclopentano')
zig = lambda n, x=120, y=300: [(x + i * 64, y - (37 if i % 2 else 0)) for i in range(n)]; chain = lambda z: ''.join(line(*a, *b) for a, b in zip(z, z[1:]))
z = zig(3, 170); svg('ethanol', chain(z[:2] + [(z[2][0] - 10, z[2][1] - 6)]) + text(z[2][0] + 4, z[2][1] + 14, 'OH', a='start')); ask('ethanol', Q, 'Etanolo')
z = zig(3, 200); svg('acetone', chain(z) + double(z[1][0], z[1][1], z[1][0], z[1][1] - 62, 1, 0) + text(z[1][0] + 6, z[1][1] - 72, 'O')); ask('acetone', Q, 'Acetone')
z = zig(6, 110); svg('hexane', chain(z)); ask('hexane', Q, 'Esano'); ask('hexane', 'Quanti atomi di carbonio ha questa molecola? Rispondi solo con un numero.', '6')
z = zig(4, 160); svg('butanoic', chain(z) + double(z[3][0], z[3][1], z[3][0] + 2, z[3][1] + 58, 1, 0) + line(*z[3], z[3][0] + 52, z[3][1] - 26) + text(z[3][0] + 4, z[3][1] + 92, 'O') + text(z[3][0] + 58, z[3][1] - 26, 'OH', a='start')); ask('butanoic', 'Quale gruppo funzionale ha questa molecola? Rispondi solo con il nome del gruppo.', 'Carbossile')
def bars(name, title, names, v, labels=False, top=None):
    t = top or max(v); s = text(280, 44, title, 24) + line(60, 480, 530, 480, 2); w = 440 / len(v)
    for i, (n, x) in enumerate(zip(names, v)): h = 380 * x / t; s += f'<rect x="{75 + i * w:.0f}" y="{480 - h:.0f}" width="{w * .62:.0f}" height="{h:.0f}" fill="#3a76c4"/>' + text(75 + i * w + w * .31, 508, n, 20) + (text(75 + i * w + w * .31, 470 - h, x, 19) if labels else '')
    for k in range(6): y = 480 - 380 * k / 5; s += line(56, y, 60, y, 2) + text(50, y + 6, f'{t * k / 5:.0f}', 15, 'end')
    svg(name, s)
bars('rain', 'Pioggia per mese (mm)', ['Gen', 'Feb', 'Mar', 'Apr', 'Mag', 'Giu'], [40, 55, 90, 70, 30, 15], top=100); ask('rain', 'In quale mese è piovuto di più? Rispondi con una parola.', 'Marzo'); ask('rain', 'In quale mese è piovuto di meno? Rispondi con una parola.', 'Giugno'); ask('rain', 'Quanti millimetri di pioggia ad aprile? Rispondi solo con un numero.', '70')
bars('votes', 'Voti per lista', ['A', 'B', 'C', 'D'], [120, 75, 160, 45], True); ask('votes', 'Quanti voti ha preso la lista B? Rispondi solo con un numero.', '75'); ask('votes', 'Quanti voti in totale? Rispondi solo con un numero.', '400')
def curve(name, title, sets, xs):
    s = text(280, 44, title, 24) + line(70, 470, 530, 470, 2) + line(70, 470, 70, 90, 2)
    for (n, c, v) in sets:
        q = [(70 + 440 * i / (len(v) - 1), 470 - 3.6 * x) for i, x in enumerate(v)]; s += ''.join(line(*a, *b, 4, c) for a, b in zip(q, q[1:])) + text(q[-1][0] - 4, q[-1][1] - 12, n, 20, 'end', c)
    s += ''.join(text(70 + 440 * i / (len(xs) - 1), 498, x, 17) for i, x in enumerate(xs)); svg(name, s)
curve('temps', 'Temperatura del forno', [('forno 1', '#c0392b', [10, 40, 70, 90, 92]), ('forno 2', '#2471a3', [10, 60, 62, 40, 20])], ['0 h', '1 h', '2 h', '3 h', '4 h']); ask('temps', 'Quale forno è più caldo dopo 4 ore? Rispondi solo con il nome.', 'Forno 1'); ask('temps', 'Quale forno è più caldo dopo 1 ora? Rispondi solo con il nome.', 'Forno 2')
def clock(name, h, m):
    s = circle(280, 280, 200, 'white', 'stroke="black" stroke-width="6"') + ''.join(text(280 + 165 * math.sin(math.pi * k / 6), 292 - 165 * math.cos(math.pi * k / 6), k or 12, 32) for k in range(12)); a, b = 2 * math.pi * (h % 12 + m / 60) / 12, 2 * math.pi * m / 60
    svg(name, s + line(280, 280, 280 + 90 * math.sin(a), 280 - 90 * math.cos(a), 11) + line(280, 280, 280 + 135 * math.sin(b), 280 - 135 * math.cos(b), 5))
for h, m in ((3, 0), (7, 30), (10, 10)): clock(f'clock{h}', h, m); ask(f'clock{h}', 'Che ora segna questo orologio? Rispondi solo con l\'ora, come 04:15.', f'{h:02d}:{m:02d}')
import random; random.seed(4)
def dots(name, n, c, noise=0):
    q = []
    while len(q) < n + noise:
        x, y = random.uniform(60, 500), random.uniform(60, 500)
        if all(math.hypot(x - a, y - b) > 88 for a, b in q): q.append((x, y))
    svg(name, ''.join(circle(x, y, 32, c) for x, y in q[:n]) + ''.join(f'<rect x="{x - 28:.0f}" y="{y - 28:.0f}" width="56" height="56" fill="#e67e22"/>' for x, y in q[n:]))
for n, k in ((4, 0), (7, 0), (5, 4), (9, 0)): dots(f'dots{n}', n, '#27ae60', k); ask(f'dots{n}', 'Quanti cerchi verdi ci sono? Rispondi solo con un numero.', str(n))
svg('order', circle(110, 280, 50, '#c0392b') + f'<rect x="230" y="230" width="100" height="100" fill="#2471a3"/>' + '<polygon points="460,225 515,330 405,330" fill="#27ae60"/>'); ask('order', 'Quale forma sta tra il cerchio e il triangolo? Rispondi con una parola.', 'Quadrato'); ask('order', 'Di che colore è la forma a destra? Rispondi con una parola.', 'Verde')
def table(name, rows, w):
    s = ''
    for i, r in enumerate(rows):
        x = 40
        for j, c in enumerate(r): s += text(x + 10, 92 + i * 56, c, 23, 'start'); x += w[j]
        s += line(40, 110 + i * 56, 40 + sum(w), 110 + i * 56, 1)
    svg(name, s + line(40, 54, 40 + sum(w), 54, 1))
table('table', [['Atleta', 'Gara 1', 'Gara 2', 'Gara 3'], ['Bruni', '14', '9', '21'], ['Costa', '18', '12', '7'], ['Danti', '6', '17', '11'], ['Esposito', '13', '20', '15']], [160, 110, 110, 100]); ask('table', 'Quanti punti ha fatto Danti nella gara 2? Rispondi solo con un numero.', '17'); ask('table', 'Chi ha vinto la gara 3? Rispondi solo con il cognome.', 'Bruni'); ask('table', 'Quanti punti ha fatto Costa nella gara 3? Rispondi solo con un numero.', '7')
node = lambda x, y, n: circle(x, y, 34, '#f4d03f', 'stroke="black" stroke-width="3"') + text(x, y + 11, n, 30); P = dict(A=(110, 120), B=(420, 110), C=(280, 270), D=(110, 440), E=(450, 430)); E = ['AC', 'BC', 'CD', 'DE']
svg('graph', ''.join(line(*P[a], *P[b], 4) for a, b in E) + ''.join(node(*P[k], k) for k in P)); ask('graph', 'A quale nodo è collegato E? Rispondi solo con la lettera.', 'D'); ask('graph', 'Quante linee partono dal nodo C? Rispondi solo con un numero.', '3')
arrow = lambda x, y, u, v: line(x, y, u, v, 6) + f'<polygon points="0,-13 26,0 0,13" transform="translate({u},{v}) rotate({math.degrees(math.atan2(v - y, u - x)):.0f})"/>'
svg('flow', ''.join(f'<rect x="{x}" y="{y}" width="150" height="70" fill="#eef" stroke="black" stroke-width="3"/>' + text(x + 75, y + 44, n, 24) for x, y, n in ((40, 60, 'Raccolta'), (370, 60, 'Lavaggio'), (370, 400, 'Taglio'), (40, 400, 'Cottura'))) + arrow(192, 95, 340, 95) + arrow(445, 132, 445, 370) + arrow(368, 435, 222, 435)); ask('flow', 'Che cosa viene subito dopo il lavaggio? Rispondi con una parola.', 'Taglio'); ask('flow', "Qual è l'ultimo passo? Rispondi con una parola.", 'Cottura')
def make(k): open(k + '.svg', 'w').write(pics[k]); subprocess.run(['qlmanage', '-t', '-s', str(W), '-o', '.', k + '.svg'], capture_output=True); os.rename(k + '.svg.png', k + '.png')
with ThreadPoolExecutor(6) as e: list(e.map(make, pics))
json.dump(items, open('quiz.json', 'w'), ensure_ascii=False); print(len(pics), 'drawings,', len(items), 'questions')
