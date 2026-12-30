"""month.py: how sure is the model of `m` (month) against `M` (minutes), with our table and with a finer one"""
import os, re, sys, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/v2', S + '/big/windows/python']; import tasks
import zerodram as zd
q = [w for k, h, w, t in tasks.T if h == 'query5'][0]
m = zd.Model(S + '/t/rel382/models/qwen4-35b.zdram', 4, 0, 4e9); ids = list(m.chat([dict(role='user', content=q)]))
STARTS = ("```sql\nSELECT strftime('%Y-%", "```sql\nSELECT strftime('%Y-%m', day) AS month, SUM(amount) AS total_amount\nFROM orders\nGROUP BY strftime('%Y-%", "In SQLite the format for year and month is '%Y-%")
for start in STARTS:
    x = ids + list(m.encode(start)); s = m.session(400); h = np.asarray(s.append(np.array(x, np.int32))); h = h[-1:] if h.ndim > 1 else h[None]
    z = np.asarray(m.scores(h), np.float64).ravel(); p = np.exp(z - z.max()); p /= p.sum(); o = np.argsort(-p)[:4]
    print([(m.decode([int(i)]), round(float(p[i]), 3)) for i in o], flush=True)
