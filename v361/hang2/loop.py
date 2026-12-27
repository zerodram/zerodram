"""loop.py PROGRAM TIMES BACKLOG: `get` with a scout whose checksum is wrong, several at once. How long does it take?"""
import sys, os, json, hashlib, http.server, threading, subprocess, time, tempfile, socketserver
from pathlib import Path
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path[:0] = [S + '/big/next/tests', S + '/big/next/python']
import test_scout
prog, times, backlog = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
t = test_scout.Scout('test_library'); test_scout.Scout.setUpClass() if hasattr(test_scout.Scout, 'setUpClass') else None
try: t.setUp()
except Exception: pass
from test_scout import text
a, _, b, _ = t.pair('library', seed=6, calm=True, text=text(6))
Shelf = test_scout.Shelf; Shelf.files, Shelf.asked = dict(a=a.read_bytes(), b=b.read_bytes()), []
class Server(http.server.ThreadingHTTPServer): request_queue_size = backlog
shelf = Server(('127.0.0.1', 0), Shelf); threading.Thread(target=shelf.serve_forever, daemon=True).start()
file = lambda k: dict(url=f'http://127.0.0.1:{shelf.server_port}/{k}', bytes=len(Shelf.files[k]), sha256=hashlib.sha256(Shelf.files[k]).hexdigest())
T = time.time(); print("ready", flush=True); root = Path(tempfile.mkdtemp(dir=S + '/t/hang2'))
def one(i):
    d = root / str(i); d.mkdir()
    (d / 'list.json').write_text(json.dumps(dict(models=[dict(id='m', file='m.zdram', name='M', **file('a'), scout=file('b') | dict(sha256='0' * 64))])))
    env = dict(os.environ, ZERODRAM_MODELS=str(d / 'list.json'), ZERODRAM_FOLDER=str(d / 'models')); t0 = time.time()
    q = subprocess.Popen([prog, 'get', 'm'], stdout=open(d / 'o', 'w'), stderr=open(d / 'e', 'w'), env=env)
    try: q.wait(12)
    except subprocess.TimeoutExpired:
        import collections; print('LAST', collections.Counter(Shelf.asked[-400:]).most_common(12)); print('STUCK', i, sorted((x.name, x.stat().st_size) for x in (d / 'models').iterdir()), '\n'.join(l[:150] for l in subprocess.run(['ps', '-axo', 'pid,ppid,etime,stat,command'], capture_output=True, text=True).stdout.splitlines() if str(q.pid) in l.split()[:2]), 'threads', threading.active_count(), 'asked', len(Shelf.asked), 'time', round(time.time() - T, 1), flush=True)
        q.kill(); return 99.
    assert 'has not arrived' in (d / 'e').read_text(), (d / 'e').read_text()
    return time.time() - t0
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(6) as p: o = sorted(p.map(one, range(times)))
print(backlog, 'median', round(o[len(o) // 2], 2), 'longest', [round(x, 2) for x in o[-5:]], 'stuck', sum(x > 90 for x in o))
import shutil; shutil.rmtree(root); os._exit(0)
