"""make.py LIST SEATS SECONDS: Qwen4 answers the questions of a list, many at once. For the training of the layer that guesses: tokens, the states after the last layer, the last state of every token."""
import os, sys, time, subprocess, numpy as np
S = os.environ['S']; sys.path.insert(0, S + '/big/next/python'); import zerodram as zd
HERE = S + '/t/again'; seats, limit = int(sys.argv[2]), float(sys.argv[3]); MOST = dict(a=450, b=650, d=500)
rows = [l.rstrip('\n').split('\t') for l in open(sys.argv[1])]; jobs = [r for r in rows if not os.path.exists(f'{HERE}/own/t-{r[0]}.i32')][::-1]; print(len(jobs), 'left of', len(rows), flush=True)
start = time.time(); rng = np.random.default_rng(int(start)); m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', None, 0, int(8.59e9)); zd.power(os.environ.get('POWER', 'auto'))
class Seat: pass
on, done, tokens, looked, stop = [], 0, 0, 0, False; told = time.time()
while jobs or on:
    if time.time() - looked > 4:
        looked = time.time(); stop = stop or looked - start > limit or os.path.exists(HERE + '/stop') or subprocess.run(['pgrep', '-f', '^/Applications/ZeroDRAM.app/Contents/MacOS'], stdout=subprocess.DEVNULL).returncode == 0
    while jobs and len(on) < seats and not stop and sum(len(x.next) for x in on) < 150:
        name, mode, _ = jobs.pop(); s = Seat(); s.name, s.most, s.next, s.ids, s.X, s.Y = name, MOST[mode], np.fromfile(f'{HERE}/q/p-{name}.i32', 'i4').tolist(), [], [], []; s.P = len(s.next); s.a = m.session(4096); on.append(s)
    if not on: break
    got = zd.run([(s.a, s.next) for s in on], states=True)
    for s, (x, y) in zip(on, got): s.ids += s.next; s.X.append(x.astype('f2')); s.Y.append(y.astype('f2'))
    tokens += len(on); I, C = m.select(np.stack([x[-1] for x, _ in got]), 40, False); keep = []
    for s, ids, c in zip(on, I, C):
        p = np.exp((c.astype('d') - c.max()) / .6); p /= p.sum(); k = int((np.cumsum(p) < .95).sum()) + 1; t = int(rng.choice(ids[:k], p=p[:k] / p[:k].sum())); n = len(s.ids) - s.P
        if t in (248044, 248046) or n >= s.most or stop:
            if n < 40 and t not in (248044, 248046): s.a.close(); continue
            np.array(s.ids[:s.P], 'i4').tofile(f'{HERE}/own/p-{s.name}.i32'); np.concatenate(s.Y).tofile(f'{HERE}/own/s-{s.name}.f16'); np.concatenate(s.X).tofile(f'{HERE}/own/x-{s.name}.f16'); np.array(s.ids, 'i4').tofile(f'{HERE}/own/t-{s.name}.i32'); s.a.close(); done += 1
        else: s.next = [t]; keep.append(s)
    on = keep
    if time.time() - told > 60: told = time.time(); print(done, 'texts', tokens, 'tokens', round(told - start), 's', round(tokens / (told - start), 1), '/s', subprocess.run([S + '/temp'], capture_output=True, text=True).stdout.strip(), flush=True)
print('end', done, 'texts', tokens, 'tokens', round(time.time() - start), 's; left', len(jobs), 'open', len(on))
