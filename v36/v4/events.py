"""events.py LOG: a simulation of the disk, the memory and the processor, with the real scores and the forecasts of a run."""
import sys, numpy as np
LOG = sys.argv[1]
_argv = sys.argv; sys.argv = ['x', LOG, '0']
src = open('logs.py').read().split('# reads by reason')[0]
exec(src)
sys.argv = _argv
size = np.fromfile('tr/table.f32', 'f4')[43 * 256:]
usual = np.fromfile('tr/table.f32', 'f4')[:43 * 256]
G = {}; R = {}; P = {}; tok = -1; FAR = 0
for k, a, b, v, t in ev1:
    if k == 2 and a == 0: tok += 1
    if k == 1: G[tok, a, b] = v; FAR = max(FAR, b + 1)
    if k == 0: R[tok, a] = v
    if k == 7: P[tok, a] = [int(x) % 257 for x in v if int(x) % 257 < 256]
T = tok + 1; L = 43
def prepare(rate, srate=.1):
    """The forecasts with the learned mean error, their order, and how sure they are."""
    bias = {}; sig = {}; out = {}
    for t in range(T):
        for l in range(L):
            for i in range(FAR):
                if (t, l, i) not in G or (t, l) not in R: continue
                b = bias.get((l, i)); g = G[t, l, i] + b if b is not None and rate else G[t, l, i]
                s = sig.get((l, i), (.14, .26, .35, .42, .48, .53)[i])
                q = np.argpartition(-g, 8)[:9]; q = q[np.argsort(-g[q])]; e = (g[q] - np.where(np.arange(9) < 6, g[q[6]], g[q[5]])) / s
                out[t, l, i] = list(zip(q.tolist(), e.tolist()))
                r = R[t, l]; o = np.argpartition(-r, 10)[:10]
                err = float(np.sqrt(np.mean((g[o] - r[o]) ** 2))); sig[l, i] = s + srate * (err - s)
                if rate:
                    d = r - G[t, l, i]; bias[l, i] = d * rate if b is None else b + rate * (d - b)
    return out
def run(fore, cap=4300., z0=(-9, -9, -9), many=6, Ta=1.2, Te=1.8, tail=.35, disk=2.35, abort=False, half=8, skip=40, fill=False, evict_hope=True):
    N = L * 256; use = np.zeros(N); state = np.zeros(N, 'i1')  # 0 out, 1 queued or coming, 2 in
    d = .5 ** (1 / half); used = 0.
    for i in np.argsort(-usual):
        if used + size[i] > cap: break
        state[i] = 2; used += size[i]
    hope = np.zeros(N, bool); wish = np.zeros(N, bool)
    now = 0.; active = []; first = []; later = []; reads = mb = wasted = 0; begin = None
    S = dict(needed=0, right=0, wrong=0, idle=0.); early = {}
    def start():
        nonlocal used, reads, mb
        while len(active) < 2:
            need = bool(first)
            if first: i = first.pop(0)
            else:
                i = -1
                while later:
                    i = later.pop(0)
                    if state[i] == 0 and hope[i]: break
                    i = -1
                if i < 0: return
            while used + size[i] > cap:
                can = np.where((state == 2) & ~wish & ~hope, use, 1e30); j = int(can.argmin())
                if can[j] >= 1e30:
                    if not need: return
                    can = np.where((state == 2) & ~wish, use, 1e30); j = int(can.argmin())
                    if can[j] >= 1e30: break
                state[j] = 0; used -= size[j]
            used += size[i]; state[i] = 1; active.append([float(size[i]), i, need])
            if begin is not None: reads += 1; mb += size[i]; S['needed'] += need
            if not need: early[i] = begin is not None
    def advance(until=None, ids=None):
        """Lets time pass: until a moment, or until these experts are there. Returns the time of the last arrival."""
        nonlocal now
        last = now
        while True:
            start()
            if ids is not None and all(state[i] == 2 for i in ids): return last
            if not active:
                if until is None: return last
                S['idle'] += (until - now) if begin is not None else 0
                now = until; return last
            speed = disk / len(active); dt = min(a[0] for a in active) / speed
            if until is not None and now + dt > until:
                for a in active: a[0] -= (until - now) * speed
                now = until; return last
            now += dt
            for a in active: a[0] -= dt * speed
            for a in [a for a in active if a[0] < 1e-6]:
                active.remove(a); state[a[1]] = 2; last = now
    for t in range(T):
        if t == skip: begin = now
        use *= d
        for l in range(L):
            hope[:] = False; later.clear()
            for i in range(len(z0)):
                f = fore.get((t, l + i, i))
                if f is None:
                    if (t, l + i) in P and (t, l + i) not in R: # by table
                        for e in P[t, l + i]: hope[(l + i) * 256 + e] = True; later.append((l + i) * 256 + e)
                    continue
                for e, z in f[:many]:
                    k = (l + i) * 256 + e; hope[k] = True
                    if z >= z0[i]: later.append(k)
            later[:] = [i for i in later if state[i] == 0]
            advance(now + Ta)
            want = [l * 256 + e for e in P[t, l]]; s = set(want)
            for i in list(early):
                if i // 256 == l:
                    if early.pop(i): S['right' if i in s else 'wrong'] += 1
            hope[l * 256:(l + 1) * 256] = False; later[:] = [i for i in later if i // 256 > l]
            if abort:
                for a in list(active):
                    if a[1] // 256 == l and a[1] not in s:
                        active.remove(a); state[a[1]] = 0; used -= size[a[1]]; mb -= a[0] if begin is not None else 0
            wish[want] = True; use[want] += 1
            first.extend(i for i in want if state[i] == 0); plan = now
            at = advance(ids=want)
            advance(max(plan + Te, at + tail))
            wish[want] = False
    n = T - skip
    return '%.0f ms  %.1f reads %.0f MB  needed %.1f right %.1f wrong %.1f  idle %.0f ms' % ((now - begin) / n, reads / n, mb / n, S['needed'] / n, S['right'] / n, S['wrong'] / n, S['idle'] / n)
if __name__ == '__main__':
    raw_, learned = prepare(0), prepare(1 / 8)
    print('as it is        ', run(raw_)); print('cap 4000        ', run(raw_, cap=4000)); print('cap 3700        ', run(raw_, cap=3700))
    print('learned         ', run(learned))
    for z in .25, .5, .75, 1, 1.5, 2: print('learned, z0', z, run(learned, z0=(z, z, z)))
    print('abort           ', run(raw_, abort=True)); print('learned abort .5', run(learned, abort=True, z0=(.5, .5, .5)))
    print('no forecasts    ', run(learned, z0=(99, 99, 99)))
