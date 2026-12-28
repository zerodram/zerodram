"""gaps.py PROGRAM_FOLDER WORDS QUESTION...: the time between the pieces of an answer as they reach the page"""
import http.client, json, os, subprocess, sys, time
S = os.environ['S']; build, words, asks = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
env = dict(os.environ, ZERODRAM_CACHE=S + '/t/lag/cache'); port = 8795
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', 'auto'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, cwd='/')
try:
    for i in range(300):
        try: c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); c.request('GET', '/health'); c.getresponse().read(); break
        except Exception: time.sleep(.1)
    time.sleep(6)
    for q in asks:
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); t0 = time.time()
        c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=q)], max_tokens=words, temperature=.6, top_p=.95, top_k=40, seed=5, stream=True, stream_options=dict(include_usage=True))), {'Content-Type': 'application/json'})
        r = c.getresponse(); at, size, buf = [], [], b''; use = None
        while True:
            l = r.readline()
            if not l: break
            if l.startswith(b'data: {'):
                j = json.loads(l[6:]); use = j.get('usage') or use; d = j['choices'][0]['delta'].get('content') if j.get('choices') else None
                if d: at.append(time.time()); size.append(len(d))
        g = sorted((b - a) * 1e3 for a, b in zip(at, at[1:])); n = len(g); T = at[-1] - at[0]
        # as a page would show it: at every 60th of a second, how many letters are new
        slow = [(round(a - at[0], 1), round((b - a) * 1e3)) for a, b in zip(at, at[1:]) if b - a > .12]
        print('%s... first %.2f s, %d tokens %.1f/s, %d pieces, %.0f letters/s; gaps ms: 10%% %.0f median %.0f 90%% %.0f 99%% %.0f worst %.0f; longer than 120 ms: %d %s' % (q[:30], at[0] - t0, use['completion_tokens'], use['completion_tokens'] / T, len(at), sum(size) / T, g[n // 10], g[n // 2], g[n * 9 // 10], g[n * 99 // 100], g[-1], len(slow), slow[:12]), flush=True); time.sleep(4)
finally: p.terminate(); p.wait()
