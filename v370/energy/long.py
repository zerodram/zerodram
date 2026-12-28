"""long.py ROWS SECONDS: passes for a long time, with the power of the cores and of the whole computer, and the temperature every 15 s"""
import os, re, subprocess, sys, time, numpy as np, zerodram as zd
S = os.environ['S']; sys.path.insert(0, S + '/big/neural/bench'); from common import usage
w, seconds = int(sys.argv[1]), float(sys.argv[2]); d = np.load(S + '/t/dna/texts.npz'); ids = [int(i) for k in d.files for i in d[k][:1500]]
def load():
    t = subprocess.run(['ioreg', '-rn', 'AppleSmartBattery'], capture_output=True, text=True).stdout; g = lambda k: int(re.search('"%s"=(\\d+)' % k, t).group(1))
    return g('AccumulatedSystemLoad'), g('SystemLoadAccumulatorCount')
if os.environ.get('MODE'): zd.power(os.environ['MODE'])
with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', int(os.environ.get('T', 8)), 0, int(8.59e9)) as m:
    time.sleep(2); s = m.session(4096); s.append(ids[:300]); at = 300; t0 = last = time.time(); e = e0 = usage(os.getpid())['energy_mj']; n = k = 0; a = load(); first = None
    while time.time() - t0 < seconds:
        if s.length + w > 4000 if hasattr(s, 'length') else at % 3700 < w: s.close(); s = m.session(4096); s.append(ids[at % 20000:at % 20000 + 8])
        h = s.append([ids[(at + j) % len(ids)] for j in range(w)]); at += w; m.select(h, 1); n += 1; k += 1
        if time.time() - last > 15:
            f = usage(os.getpid())['energy_mj']; b = load(); t = time.time()
            if first is None and b != a: first = (b, t)
            print('%3.0f s: %.1f passes/s, cores %.1f W, %s' % (t - t0, k / (t - last), (f - e) / 1e3 / (t - last), subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.strip()), flush=True); last, e, k = t, f, 0
    b = load()
    print('all: %.1f passes/s, cores %.2f W, whole computer %.2f W (%d s)' % (n / (time.time() - t0), (usage(os.getpid())['energy_mj'] - e0) / 1e3 / (time.time() - t0), (b[0] - a[0]) / max(1, b[1] - a[1]) / 1e3, b[1] - a[1]), flush=True)
