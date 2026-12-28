"""exam.py BUILD EFFORT...: 16 questions with one right answer each, with the beginning of the prompt that belongs to the effort and with the other one"""
import http.client, json, os, re, socket, subprocess, sys, time
S = os.environ['S']; build = sys.argv[1]; END = '\nEnd with a line "Answer: X" (X: only the number or the word).'
Q = [("Quanto fa 17 * 23 + 89?", '480'), ("Un treno parte alle 14:35 e arriva alle 17:10. Quanti minuti dura il viaggio?", '155'),
     ("Ho 3 scatole con 12 mele ciascuna. Ne mangio 7, poi regalo un terzo di quelle rimaste, arrotondato per difetto. Quante ne restano?", '20'),
     ("What is the sum of the first 20 odd numbers?", '400'), ("Anna è più alta di Bea. Carla è più bassa di Bea. Dora è più alta di Anna. Chi è la seconda più alta?", 'anna'),
     ("What does this Python print? print(sum(x for x in range(1, 20) if x % 3 == 0 and x % 2 == 1))", '27'), ("What does this Python print? a = [1, 2, 3]; b = a; b.append(4); print(len(a) * sum(b))", '40'),
     ("Quanti giorni passano dal 28 febbraio 2024 al 3 marzo 2024?", '4'), ("A shirt costs 40 euros after a 20% discount. What was the original price in euros?", '50'),
     ("Quale numero continua la serie 2, 6, 12, 20, 30?", '42'), ("Qual è il pH di una soluzione 0,01 M di HCl?", '2'), ("Quante moli ci sono in 36 g di acqua?", '2'),
     ("If 5 machines make 5 pieces in 5 minutes, how many minutes do 100 machines need for 100 pieces?", '5'),
     ("Una lumaca in un pozzo di 10 m sale 3 m di giorno e scivola 2 m di notte. In quale giorno esce?", '8'),
     ("How many times does the digit 1 appear when you write the numbers from 1 to 30?", '13'), ("Se ieri era due giorni dopo lunedì, che giorno è domani?", 'venerd|friday')]
def run(other, effort):
    with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
    env = dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-exam', ZERODRAM_FOLDER=S + '/t/pair/models'); env.pop('ZD_OTHER', None)
    if other: env['ZD_OTHER'] = '1'
    p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', 'auto', '--readings', '0'], env=env, stderr=subprocess.DEVNULL)
    try:
        for _ in range(400):
            try: c = http.client.HTTPConnection('127.0.0.1', port, timeout=300); c.request('GET', '/health'); c.getresponse().read(); break
            except OSError: time.sleep(.05)
        right, words, wrong, t = 0, 0, [], time.time()
        for q, a in Q:
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=300)
            c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=q + END)], temperature=0, max_tokens=1000, reasoning_effort=effort, thinking_budget=500, store=False)), {'Content-Type': 'application/json'})
            r = json.loads(c.getresponse().read()); m = r['choices'][0]['message']; said = m['content']; got = re.findall(r'[Aa]nswer\W+([\w.,]+)', said)
            ok = bool(got) and (re.match(a, got[-1].lower()) is not None if not a.isdigit() else re.fullmatch(a + r'[.,]?0*[.,]?', got[-1]) is not None)
            right += ok; words += r['usage']['completion_tokens']; (ok or wrong.append((q[:40], (got or [said[-60:]])[-1])))
        print('other beginning' if other else 'own beginning  ', effort, right, 'of', len(Q), 'right', words, 'tokens', round(time.time() - t), 's', wrong, flush=True)
    finally: p.terminate(); p.wait()
for effort in sys.argv[2:]:
    for other in (0, 1) if ':' not in effort else (int(effort.split(':')[1]),): run(other, effort.split(':')[0])
