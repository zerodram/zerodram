"""steady.py T FIX ROWS [SECONDS]: passes at a fixed step, after a while: passes per second, watts of the whole computer (SMC) and of the cores, temperature"""
import os, subprocess, sys, time, numpy as np
S = os.environ['S']; T, fix, w = sys.argv[1:4]; seconds = float(sys.argv[4]) if len(sys.argv) > 4 else 12
if fix != '-': os.environ['FIX'] = fix
import zerodram as zd
sys.path.insert(0, S + '/big/neural/bench'); from common import usage
w = int(w); d = np.load(S + '/t/dna/texts.npz'); ids = [int(i) for k in d.files for i in d[k][:1500]]
zd.power('auto' if fix != '-' else os.environ.get('MODE', 'full'))
with zd.Model(S + '/t/pair/models/qwen4-35b.zdram', int(T), 0, int(float(os.environ.get('MEMORY', '8.59e9')))) as m:
    s = m.session(4096); s.append(ids[:300]); at = 300; t0 = time.time(); n = 0; begin = None
    while True:
        if at % 3000 < w: s.close(); s = m.session(4096); s.append(ids[at:at + 300]); at += 300
        h = s.append(ids[at:at + w]) if w == 1 else zd.run([(s, ids[at:at + w])])[0][-1]; at += w; m.select(h, 1); n += 1; now = time.time()
        if begin is None and now - t0 > 8:
            begin, n = now, 0; e = usage(os.getpid())['energy_mj']; p = subprocess.Popen([S + '/t/watt/smc', str(seconds)], stdout=subprocess.PIPE, text=True)
        if begin and now - begin > seconds + .3: break
    e = (usage(os.getpid())['energy_mj'] - e) / 1e3; watts = float(p.communicate()[0].split('mean')[1].split()[0]); t = now - begin
    print('threads %s step %s rows %d: %.1f passes/s = %.1f ms; cores %.1f W, computer %.1f W = %.3f J a pass; %s' % (T, fix, w, n / t, 1e3 * t / n, e / t, watts, watts * t / n, subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.strip()), flush=True)
