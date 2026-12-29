import sys, os, numpy as np
sys.argv, args = [sys.argv[0], ''], sys.argv[1:]
exec(open(os.environ['S'] + '/t/v2/mend2.py').read().split("begin = time.time()")[0])
for p in args:
    f, h, m, d = head(p); bad = []
    for i in range(0, len(d), 1):
        try: b = record(f, d[i]); 
        except AssertionError: bad.append(i); continue
        u = np.frombuffer(b, '<f4', 4)
        if i < 6: print(i, d[i], u)
    print(p, h[11], m[-1] & 0xffff, len(bad), 'bad', bad[:10], (d['at'] & MASK).max(), (d['at'] & PAGE - 1).max())
