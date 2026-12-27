import json, sys, math
C = {}
for f in ('costs1.json', 'costs2.json'):
    for k, (a, b) in json.load(open(f)).items():
        P, R = map(int, k.split()); x = min(v for v in a.values() if v); y = [v for v in b.values() if v]
        C[P, R] = x + (y[0] if y else .12)
def load(n): return [[int(c) for c in l.split()[1:]] for l in open('../prof/counts%d.txt' % n)]
def plan(jobs, shapes, extra=.05):
    """shapes {R: P}. Time of a layer."""
    Rs = sorted(shapes); slot = {R: C[shapes[R], R] / shapes[R] + extra for R in Rs}
    top = Rs[-1]
    have = {R: 0 for R in Rs}
    used = 0
    for c in jobs:
        while c > top: have[top] += 1; c -= top
        # best single class or two classes
        best = None
        for a in Rs:
            if a >= c: o = (slot[a], (a,)); best = min(best or o, o)
            for b in Rs:
                if b <= a and a + b >= c: o = (slot[a] + slot[b], (a, b)); best = min(best or o, o)
        for a in best[1]: have[a] += 1
    # batches; the rest of a class moves up if there is a free slot
    t, carry, n = 0, 0, 0
    total = 0
    for R in Rs:
        P = shapes[R]
        k = have[R] + carry
        full, rest = divmod(k, P)
        # move the rest up when the next class would have free slots anyway
        total += full * C[P, R]; n += full
        carry = 0
        if rest:
            i = Rs.index(R)
            if i + 1 < len(Rs):
                P2 = shapes[Rs[i + 1]]; free = -have[Rs[i + 1]] % P2
                if rest <= free: carry = rest; continue
            total += C[P, R]; n += 1
    return total, n, sum(have.values())
sets = {
 'today-like': {64: 1, 128: 1, 256: 1, 512: 1, 1024: 1, 2048: 1},
 'powers, 8': {64: 8, 128: 8, 256: 8, 512: 8, 1024: 4, 2048: 2, 4096: 1},
 'powers, 16': {64: 16, 128: 16, 256: 16, 512: 8, 1024: 4, 2048: 2, 4096: 1},
 'to 2048': {64: 8, 128: 8, 256: 8, 512: 8, 1024: 4, 2048: 2},
 'to 2048, 1': {64: 8, 128: 8, 256: 8, 512: 8, 1024: 4, 2048: 1},
 'from 128': {128: 8, 256: 8, 512: 8, 1024: 4, 2048: 2, 4096: 1},
 'fine': {64: 8, 128: 8, 192: 8, 256: 8, 384: 8, 512: 8, 768: 4, 1024: 4, 1536: 2, 2048: 2, 3072: 1, 4096: 1},
 'middle': {128: 8, 256: 8, 384: 8, 512: 8, 768: 4, 1024: 4, 2048: 2, 4096: 1},
 'few': {128: 8, 256: 8, 512: 8, 1024: 4, 4096: 1},
}
for n in (4096, 26600):
    J = load(n)
    print(n, 'tokens, rows', sum(map(sum, J)))
    for name, s in sets.items():
        r = [plan(j, s) for j in J]
        print('   %-12s %6.2f s  %5d batches %6d unpacked' % (name, sum(a[0] for a in r) / 1000, sum(a[1] for a in r), sum(a[2] for a in r)))
