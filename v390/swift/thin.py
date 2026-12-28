"""thin.py FOLDER RANK NAME ...: the two thin matrices that a fine-tuning has added to a matrix, from the published numbers before and after it. These are bfloat16: every number after it is
the nearest one to the old number plus the change, so it tells between which two values the change lies. We look for a change of a low rank that lies between them everywhere:
those numbers of it that do not are moved to the nearer end, the best matrix of that rank is taken, and so on. If the published numbers come out again when the change is added to the old ones and
rounded, it is the right one. DEVICE, ROUNDS. FOLDER: of delta.py with save"""
import os, sys, time, torch
start = time.time(); log = lambda *a: print(f'{time.time() - start:6.0f} s ', *a, flush=True); dev = os.environ.get('DEVICE', 'cuda' if torch.cuda.is_available() else 'cpu'); torch.manual_seed(0)
def ends(a, b):
    """The lowest and the highest change that make the number b become a. a, b: bfloat16"""
    i = a.view(torch.int16).int() & 0xffff; m, s = i & 0x7fff, i >> 15; near = lambda m: (m.clamp(min=0, max=0x7f7f) << 16).view(torch.float32).double(); x = near(m); up, down = (x + near(m + 1)) / 2, torch.where(m > 0, (x + near(m - 1)) / 2, -near(m + 1) / 2)
    lo, hi = torch.where(s > 0, -up, down), torch.where(s > 0, -down, up); b = b.double(); return (lo - b).float(), (hi - b).float()
def thin(a, b, r, rounds, extra=8, say=None):
    """U [n, r], V [r, m]. And how many of the numbers come out again"""
    lo, hi = ends(a, b); n, m = lo.shape; mid = torch.where((lo <= 0) & (hi >= 0), 0., (lo + hi) / 2); V = torch.linalg.qr(torch.randn(m, r + extra, device=lo.device))[0]; X = mid.clone(); P = torch.zeros_like(X); old = P; t = 1.
    for i in range(rounds):
        V = torch.linalg.qr(X.T @ (X @ V))[0] if i % 25 else torch.linalg.qr(X.T @ (X @ torch.linalg.qr(X.T @ (X @ V))[0]))[0]; Y = X @ V; u, s, w = torch.linalg.svd(Y, full_matrices=False); new = (u[:, :r] * s[:r]) @ (w[:r] @ V.T)
        t1 = (1 + (1 + 4 * t * t)**.5) / 2; look = new + (t - 1) / t1 * (new - old); bad = ((new < lo) | (new > hi)).float().mean().item()
        if i and bad > last * 1.02: t1, look = 1., new  # start the momentum again
        last = bad; old, t = new, t1; X = look.clamp(lo, hi) + 0 * look if False else look + 1.6 * (look.clamp(lo, hi) - look)
        if say and i % say == say - 1: log(f'   round {i + 1}: {1 - bad:.5f} of the numbers come out again, size {s[:r].square().sum().sqrt():.4f}, last value {s[r - 1]:.5f}, next {s[r]:.5f}')
        if bad == 0: break
    return u[:, :r] * s[:r], w[:r] @ V.T, 1 - last, s
if __name__ == '__main__':
    r, rounds = int(sys.argv[2]), int(os.environ.get('ROUNDS', 200))
    for name in sys.argv[3:]:
        a, b = (x.to(dev) for x in torch.load(f'{sys.argv[1]}/{name}.pt')); out = torch.rand(a.shape, device=dev) < .05; U, V, good, s = thin(a, b, r, rounds, say=max(1, rounds // 4)); P = U @ V; c = (b.double() + P.double()).to(torch.bfloat16)
        log(f'{name} {tuple(a.shape)} rank {r}: {(c == a).float().mean():.5f} of the published numbers come out again ({(a == b).float().mean():.3f} are the old ones), of the changed ones {(c == a)[a != b].float().mean():.4f}; values', ' '.join(f'{v:.4f}' for v in s.tolist()))
