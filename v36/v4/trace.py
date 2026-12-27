"""trace.py MODEL MEMORY_MB COUNT TEXT|own.json FOLDER: one exact pass over a text; the engine of the lab (roughbuild4) writes the
scores, the choice and the shares of every layer to the folder."""
import json, os, sys, time
from pathlib import Path
path, memory, count, text, folder = sys.argv[1], float(sys.argv[2]) * 1e6, int(sys.argv[3]), sys.argv[4], Path(sys.argv[5])
folder.mkdir(parents=True, exist_ok=True)
for f in folder.iterdir(): f.unlink()
os.environ['ZD_SCORES'] = str(folder)
import numpy as np, zerodram as zd
from zerodram import core
dll = core.library()
with zd.Model(path, 4, 0, memory) as m:
    ids = (np.array(json.load(open(text))['ids'], 'i8') if text.endswith('.json') else m.encode(open(text).read()))[:count]; n = len(ids)
    t = time.time()
    with m.session(n + 8) as s:
        lanes, x, before = (core.Lane * n)(), np.empty((n, m.dim), 'f'), np.arange(-1, n - 1, dtype='i4'); before[0] = -2
        for j, i in enumerate(ids): lanes[j] = core.Lane(s.h, int(i), x[j:].ctypes.data)
        core.check(dll.zd_run_tree(lanes, before.ctypes.data, n))
    np.save(folder / 'states.npy', x); np.save(folder / 'ids.npy', ids)
    st = m.stats()
    print(os.path.basename(text), n, 'tokens', round(time.time() - t, 1), 's', 'read', st['experts_read'], 'moved GB', round(st['moved'] / 1e9, 1), flush=True)
