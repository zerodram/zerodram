"""Four more texts that I wrote. None of them was used for the rounding of the eye."""
import json, subprocess, os, struct
T = {
 'trains': ('Menlo', 13, 19, """Abfahrt  Zug       Ziel                 Gleis
06:12    RE 4417   Brandenburg          3
06:27    S 7       Potsdam Hbf          8
06:41    ICE 902   Hamburg-Altona       12
06:58    RB 23     Golm                 5  (+4 min)
07:03    EC 176    Praha hl.n.          11
07:19    RE 1      Frankfurt (Oder)     2
07:36    ICE 1507  Leipzig, Erfurt      14 fällt aus"""),
 'code': ('Courier', 14, 20, """def moving_average(values, width=5):
    if width < 1 or width > len(values):
        raise ValueError(f"bad width: {width}")
    total = sum(values[:width])
    result = [total / width]
    for i in range(width, len(values)):
        total += values[i] - values[i - width]
        result.append(total / width)
    return result  # len(values) - width + 1 numbers"""),
 'notes': ('Noteworthy', 16, 27, """Riunione del 14 marzo, sala piccola
- Marta porta i campioni 5, 9 e 17 entro venerdì
- il forno 2 perde 30 gradi dopo due ore: chiamare Bassi
- ordinare 12 filtri da 0,45 micron (codice FL-2208)
- budget rimasto: 3.480 euro, non 4.380!
- prossima volta: grafici delle prove di trazione"""),
 'recipe': ('Palatino', 15, 22, """Lemon and almond biscuits (makes about 28)
Beat 170 g of soft butter with 140 g of sugar until pale. Add one egg, the zest of two
lemons and a pinch of salt. Fold in 210 g of flour, 90 g of ground almonds and half a
teaspoon of baking powder. Rest the dough in the fridge for 45 minutes, roll it out to
6 mm and cut rounds of 5 cm. Bake at 175 °C for 11 to 13 minutes: the edges should
just begin to brown. They keep for ten days in a closed tin."""),
}
json.dump({k: v[3] for k, v in T.items()}, open('texts2.json', 'w'), ensure_ascii=False)
esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;').replace(' ', '\u00a0')
for k, (font, size, line, text) in T.items():
    n = text.split('\n'); w = int(max(len(x) for x in n) * size * (.62 if font in ('Menlo', 'Courier') else .5)) + 60; h = len(n) * line + 50; m = max(w, h)
    b = ''.join(f'<text x="30" y="{35 + i * line}" font-size="{size}">{esc(x)}</text>' for i, x in enumerate(n))
    open(k + '.svg', 'w').write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{m}" height="{m}" viewBox="0 0 {m} {m}" font-family="{font}"><rect width="{m}" height="{m}" fill="white"/>{b}</svg>')
    subprocess.run(['qlmanage', '-t', '-s', str(m), '-o', '.', k + '.svg'], capture_output=True); os.rename(k + '.svg.png', k + '.png'); subprocess.run(['sips', '-c', str(h), str(m), '--cropOffset', '1', '1', k + '.png', '--out', k + '.png'], capture_output=True)
    d = open(k + '.png', 'rb').read(); print(k, struct.unpack('>II', d[16:24]), 'letters', len(text))
