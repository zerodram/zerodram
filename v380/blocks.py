"""blocks.py BUILD GAP COUNT LETTERS: a text that comes in blocks, as the page sends it, each GAP seconds after the last one"""
import http.client, json, os, subprocess, sys, time, socket
S = os.environ['S']; build, gap, count, size = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', 'auto', '--tied', '--readings', '0'], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-blocks', ZERODRAM_FOLDER=S + '/t/pair/models'), stdin=subprocess.PIPE, stderr=open(S + '/t/mega/blocks.err', 'w'))
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
def call(text, most=0):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=300); c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text)], max_tokens=most, temperature=0, reasoning_effort='none', store=False, **({'continue_final_message': True} if not most else {}))), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
try:
    for _ in range(400):
        try: socket.create_connection(('127.0.0.1', port), 1).close(); break
        except OSError: time.sleep(.05)
    text = open(S + '/t/mega/page/manual.txt').read(); call('Hello', 4); time.sleep(4); begin = time.time(); at = 5000; T = []; N = []
    for i in range(count):
        t = time.time(); r = call('A text:\n' + text[5000:5000 + size * (i + 1)]); T.append(time.time() - t); u = r['usage']; N.append(u['prompt_tokens'] - u['prompt_tokens_details']['cached_tokens'])
        if i < count - 1: time.sleep(gap)
    t = time.time(); r = call('A text:\n' + text[5000:5000 + size * count] + '\n\nWhat is this text about? One sentence.', 40); z = r['zerodram']
    print(f"{os.path.basename(build)} gap {gap}: {sum(N)} tokens, blocks", ' '.join(f'{a:.2f}' for a in T), f"= {sum(T):.2f} s, {sum(N) / sum(T):.0f}/s; then first word {z['first_ms'] / 1e3:.2f}, {(r['usage']['completion_tokens'] - 1) / (z['total_ms'] - z['first_ms']) * 1e3:.1f}/s, {heat()} C", flush=True)
finally: p.terminate(); p.wait()
