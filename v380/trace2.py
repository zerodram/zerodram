"""trace.py TOKENS [ANSWER] [MEMORY]: reads so much of the text, asks for a summary of a part of it, writes an answer. The library tells what was read again."""
import os, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; N = int(sys.argv[1]); A = int(sys.argv[2]) if len(sys.argv) > 2 else 200; G = float(sys.argv[3]) if len(sys.argv) > 3 else 8.59
import resource, subprocess
def foot():
    o = subprocess.run(['/usr/bin/footprint', '-p', str(os.getpid())], capture_output=True, text=True).stdout
    import re; g = re.search(r'Footprint: ([0-9.]+ [KMG]B)', o); return g.group(1) if g else '?'
ids = [int(i) for i in np.load(S + '/t/mega/perl.npy')[:N]]
with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 0, 64, int(G * 1e9)) as m:
    zd.power('auto')
    a = [int(i) for i in m.chat([dict(role='user', content='@@')], thinking=False)] if False else None
    head = m.encode('<|im_start|>user\nHere is a text.\n\n', True); tail = m.encode('\n\nWhat does this text say about references, and which mistakes does it warn of? Give examples.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n', True)
    all4 = [int(i) for i in head] + ids + [int(i) for i in tail]
    s = m.session(len(all4) + A + 64); t0 = time.time(); at = 0; STEP = 16384
    while at < len(all4) - 1:
        c = min(STEP, len(all4) - 1 - at); t = time.time(); s.append(all4[at:at + c]); at += c
        print('%d tokens, %.0f/s, %s deg, %.2f GB in memory, %.2f in the file, process %s' % (at, c / (time.time() - t), os.popen(S + '/temp').read().split()[0], (s.size() - s.filed()) / 1e9, s.filed() / 1e9, foot()), flush=True)
    print('read %d in %.1f s' % (at, time.time() - t0), flush=True)
    x = all4[-1]; out = []; t = time.time()
    for i in range(A):
        h = s.append([x]); top, _ = m.select(h, 1); x = int(top[0]); out.append(x)
        if i == 19: t20 = time.time()
    print('%d words, %.1f/s after the first 20' % (A, (A - 20) / (time.time() - t20)), flush=True); print(m.decode(out)[:600])
    print(os.popen(S + '/temp').read().split()[0], 'deg,', '%.2f GB in memory, %.2f in the file' % ((s.size() - s.filed()) / 1e9, s.filed() / 1e9), 'process', foot())
