"""cut.py BUILD...: a question comes while a long text is being read: the reading stops, and the passages for the question are read. Seconds to the first word"""
import http.client, json, os, subprocess, sys, time, socket
S = os.environ['S']; heat = lambda: float(subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0])
text = open(S + '/t/mega/page/manual.txt').read()
def body(t, most): return json.dumps(dict(messages=[dict(role='user', content=t)], max_tokens=most, temperature=0, reasoning_effort='none', store=False, stream=True, stream_options=dict(include_usage=True)))
def run(build):
    for _ in range(90):
        if heat() < 41: break
        time.sleep(1)
    with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
    p = subprocess.Popen([build + '/zerodram', 'serve', S + '/t/pair/models/qwen4-35b.zdram', '--port', str(port), '--power', 'auto', '--tied', '--readings', '0'], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-blocks', ZERODRAM_FOLDER=S + '/t/pair/models'), stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    def send(t, most): c = http.client.HTTPConnection('127.0.0.1', port, timeout=100); c.request('POST', '/v1/chat/completions', body(t, most), {'Content-Type': 'application/json'}); return c
    try:
        for _ in range(400):
            try: socket.create_connection(('127.0.0.1', port), 1).close(); break
            except OSError: time.sleep(.05)
        send('Hello', 4).getresponse().read(); time.sleep(4); out = []
        for k in range(3):
            c = send(f'Text {k}:\n' + text[60000 * k:60000 * k + 24000], 1); r = c.getresponse(); time.sleep(3); c.sock and c.sock.close(); r.close(); c.close(); time.sleep(.08)
            t = time.time(); c = send(f'Question {k}. Here are some passages:\n' + text[60000 * k + 30000:60000 * k + 36000] + '\n\nWhat are they about? One sentence.', 30); r = c.getresponse(); first = None
            for line in r:
                if b'"content"' in line and first is None and b'""' not in line: first = time.time() - t
            out.append(first or 0); time.sleep(5)
        print(os.path.basename(build), 'first word after', ' '.join(f'{x:.2f}' for x in out), f's, {heat():.0f} C', flush=True)
    finally: p.terminate(); p.wait()
for b in sys.argv[1:]: run(S + '/t/mega/' + b)
