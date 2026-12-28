"""final.py OUT [POWER]: pictures of our own through the server of the app: how long it looks, the first word, the next question, memory. Only own drawings, no paths in the output"""
import subprocess, os, sys, json, time, urllib.request, base64, struct
S = os.environ['S']; APP = S + '/t/eye/app/ZeroDRAM.app/Contents/Helpers/zerodram'; PORT = 8437; U = f'http://127.0.0.1:{PORT}'; out = open(sys.argv[1], 'w'); power = sys.argv[2] if len(sys.argv) > 2 else 'auto'
def say(*a): print(*a, flush=True); print(*a, file=out, flush=True)
user = lambda: subprocess.run(['pgrep', '-f', '^/Applications/ZeroDRAM.app/Contents/MacOS'], capture_output=True).returncode == 0
assert not user(), 'the app of the user is open'
heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])
p = subprocess.Popen([APP, 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--tied', '--port', str(PORT), '--power', power], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=dict(os.environ, ZERODRAM_FOLDER=S + '/t/pair/models'))
def call(path, body=None, kind='application/json'):
    r = urllib.request.Request(U + path, body if isinstance(body, bytes) or body is None else json.dumps(body).encode(), {'Content-Type': kind})
    with urllib.request.urlopen(r, timeout=100) as f: return json.loads(f.read())
def stream(messages, **o):
    t0 = time.time(); r = urllib.request.Request(U + '/v1/chat/completions', json.dumps(dict(messages=messages, stream=True, stream_options=dict(include_usage=True)) | o).encode(), {'Content-Type': 'application/json'}); text = ''; at = []; use = None
    with urllib.request.urlopen(r, timeout=100) as f:
        for l in f:
            if l.startswith(b'data: {'):
                j = json.loads(l[6:]); use = j.get('usage') or use
                for c in j.get('choices', []):
                    d = c['delta'].get('content')
                    if d: text += d; at.append(time.time())
    return text, at[0] - t0, (use['completion_tokens'] - 1) / max(1e-9, at[-1] - at[0]), use
peak = lambda: float(subprocess.run(['footprint', '-p', str(p.pid), '-f', 'bytes'], capture_output=True, text=True).stdout.split('phys_footprint_peak:')[1].split()[0]) / 1e6
Q = [('shapes', 'pics/shapes', 'Quali forme ci sono, e di che colore?', 'Quale forma è più a destra?'), ('chart', 'pics/chart', 'In quale mese si vendono più libri, e quanti?', 'E in quale mese meno?'),
     ('receipt', 'pics/receipt', 'Quanto è il totale, e che cosa costa di più?', 'Scrivi tutte le voci in una tabella.'), ('molecule', 'pics/molecule', 'Quale molecola è disegnata?', 'Quanti atomi di carbonio ha?'),
     ('a timetable', 'text/trains', 'Da quale binario parte il treno per Praga, e a che ora?', 'Quale treno non viaggia?'), ('a program', 'text/code', 'What does this function return for [1, 2, 3, 4, 5, 6]?', 'What happens if width is 0?'),
     ('a recipe', 'text/recipe', 'How long do they bake, and at what temperature?', 'How much sugar does it need?'), ('notes', 'text/notes', 'Che cosa deve portare Marta, ed entro quando?', 'Quanto è il budget rimasto?'),
     ('a screen of 2940 x 1912', 'work/big/screen', 'Che cosa si vede in questa schermata? Tre frasi.', 'Qual è la prima riga di testo?')]
try:
    for _ in range(300):
        try: call('/health'); break
        except Exception: time.sleep(.1)
    time.sleep(3); stream([dict(role='user', content='Ciao!')], max_tokens=30, temperature=0)
    say(f'power {power}, temperature 0, no thoughts. Seconds: looking (tokens of the picture), first word after that, tokens per second, first word of the next question')
    say(f'peak before the first picture {peak():.0f} MB'); times = []
    for name, f, q, q2 in Q:
        if user(): say('stopped'); break
        raw = open(f'{S}/t/eye/{f}.png', 'rb').read(); w, h = struct.unpack('>II', raw[16:24]); t = time.time(); v = call('/see', raw, 'image/png'); t = time.time() - t
        m = [dict(role='user', content=[dict(type='image_url', image_url=dict(url=v['name'])), dict(type='text', text=q)])]; a = stream(m, max_tokens=160, temperature=0); m += [dict(role='assistant', content=a[0]), dict(role='user', content=q2)]; b = stream(m, max_tokens=160, temperature=0)
        say(f"{name}, {w} x {h}: {t:.2f} ({v['rows']} x {v['columns']} = {v['rows'] * v['columns']}{', has details that are lost' if v['fine'] else ''}), {a[1]:.2f}, {a[2]:.1f}, {b[1]:.2f} | {heat():.0f} °C, peak {peak():.0f} MB\n  {q} -> {a[0]!r}\n  {q2} -> {b[0]!r}")
    # the same picture and question at once, without looking before
    for name, f, q, _ in Q[:3]:
        if user(): break
        raw = open(f'{S}/t/eye/{f}.png', 'rb').read(); d = 'data:image/png;base64,' + base64.b64encode(raw + b'\0').decode(); a = stream([dict(role='user', content=[dict(type='image_url', image_url=dict(url=d)), dict(type='text', text='Rispondi in italiano. ' + q)])], max_tokens=60, temperature=0); say(f'{name}, question and picture at once: first word after {a[1]:.2f}')
    say(f'peak {peak():.0f} MB')
finally:
    p.stdin.close()
    try: p.wait(10)
    except subprocess.TimeoutExpired: p.kill()
