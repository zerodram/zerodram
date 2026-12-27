"""far.py MODEL N MODE [GB]: a chat with a text of N tokens in which three invented facts stand (after 1%, in the middle, after 95%), and questions about them."""
import os, subprocess, sys, time
import numpy as np, zerodram as zd
M, N, MODE = sys.argv[1], int(sys.argv[2]), sys.argv[3]; GB = float(sys.argv[4]) if len(sys.argv) > 4 else 8.59
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
heat = lambda: subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.split()[0]
zd.power(MODE)
text = open(S + '/t/prof/public.txt', encoding='utf-8').read()
facts = ['\n\nThe harbour master of Lindenau keeps the key of the lighthouse in a blue teapot.\n\n', '\n\nThe orchestra of Port Sabel plays only on Thursdays, because the hall belongs to the fire brigade.\n\n',
         '\n\nThe baker Ottavia Renn has 317 hourglasses, and one of them runs backwards.\n\n']
ask = '\n\nThese are the files of a project. Somebody has hidden three sentences in them that have nothing to do with it. Answer in three short lines: 1. Where does the harbour master of Lindenau keep the key of the lighthouse? 2. When does the orchestra of Port Sabel play, and why? 3. How many hourglasses does the baker have, and what is her name?'
with zd.Model(M, None, 32 | 64, int(GB * 1e9)) as m:
    ids = m.encode(text).tolist(); at = [int(N * x) for x in (.01, .5, .95)]; assert len(ids) >= N, len(ids)
    body = ids[:at[0]] + m.encode(facts[0]).tolist() + ids[at[0]:at[1]] + m.encode(facts[1]).tolist() + ids[at[1]:at[2]] + m.encode(facts[2]).tolist() + ids[at[2]:N]
    whole = m.encode(f'<|im_start|>user\n', special=True).tolist() + body + m.encode(ask).tolist() + m.encode('<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n', special=True).tolist()
    with m.session(len(whole) + 400) as s:
        t = time.time(); h = s.append(whole); t = time.time() - t
        print(f'{len(whole)} tokens read in {t:.1f} s, {len(whole) / t:.0f}/s, {heat()} degrees, neural {m.stats()["neural"]}', flush=True)
        out = []; stop = {int(m.encode(x, special=True)[0]) for x in ('<|im_end|>', '<|endoftext|>')}; t = time.time()
        while len(out) < 200:
            k = int(m.select(h, 1)[0][0, 0])
            if k in stop: break
            out.append(k); h = s.append([k])
        t = time.time() - t
        print(m.decode(out)); print(f'{len(out)} tokens written, {len(out) / t:.1f}/s, {heat()} degrees')
        h = s.append(m.encode('<|im_end|>\n<|im_start|>user\nDescribe in about 200 words what this project does and what its limits are.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n', special=True).tolist()); out = []; at = [time.time()]
        while len(out) < 300:
            k = int(m.select(h, 1)[0][0, 0])
            if k in stop: break
            out.append(k); h = s.append([k]); at.append(time.time())
        n = len(out); print(m.decode(out)); print(f'{n} tokens written, {n / (at[-1] - at[0]):.1f}/s, the last half {(n - n // 2) / (at[-1] - at[n // 2]):.1f}/s, {heat()} degrees, peak {m.stats()}')
