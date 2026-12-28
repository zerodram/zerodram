"""front.py URL OUT.zdram: a file of the full size with holes that only has what large/thin.py reads of a hybrid model: its header, the table of its layers and their vectors. Everything comes through range requests"""
import concurrent.futures, os, struct, sys, urllib.request
sys.path.insert(0, os.environ.get('TREE', '/content/thin') + '/python'); sys.path.insert(0, os.environ.get('TREE', '/content/thin') + '/large')
from zerodram.convert import HEADER
from zerodram.large import HYBRID_LAYER, HYBRID_MORE, MORE
url, out = sys.argv[1:3]
def get(a, n):
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'LocalAssistant/1.0', 'Range': f'bytes={a}-{a + n - 1}'}), timeout=60) as r: x = r.read()
            assert len(x) == n; return x
        except Exception as e: last = e
    raise last
top = get(0, 1 << 16); h = struct.unpack_from(HEADER, top); place = struct.unpack_from(HYBRID_MORE[0], top, struct.calcsize(HEADER) + struct.calcsize(MORE))[0]; size = struct.calcsize(HYBRID_LAYER); table = get(place, h[4] * size); os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
with open(out, 'w+b') as f:
    f.truncate(h[11]); f.seek(0); f.write(top); f.seek(place); f.write(table); fronts = [struct.unpack_from(HYBRID_LAYER, table, i * size)[-1] for i in range(h[4])]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for at, x in zip(fronts, pool.map(lambda at: get(at, 1 << 18), fronts)): f.seek(at); f.write(x)  # 6 * 8192 + 2 * 2048 + 2 * 12352 half precision numbers at most
print(out, h[11], 'bytes,', h[4], 'layers')
