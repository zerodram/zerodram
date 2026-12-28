"""steps.py FOLDER NAME ...: how the published numbers have changed, for every size of the step between two neighbouring numbers"""
import sys, torch
for name in sys.argv[2:]:
    a, b = torch.load(f'{sys.argv[1]}/{name}.pt'); i, j = ((x.view(torch.int16).int() & 0x7fff) for x in (a, b)); turned = ((a.view(torch.int16) ^ b.view(torch.int16)) < 0) & (j > 0); n = i - j; e = j >> 7; print(name, tuple(a.shape), 'signs turned', turned.float().mean().item())
    for x in range(int(e.max()), max(int(e.max()) - 16, 0), -1):
        t = e == x
        if t.sum() < 50: continue
        k = n[t]; sg = torch.sign(b[t].float()); d = (a[t].float() - b[t].float()); print(f'  2^{x - 127:4d} {int(t.sum()):8d} numbers, step {2.**(x - 134):.2e}: same {(k == 0).float().mean():.4f}, one step away from zero {(k == 1).float().mean():.4f}, towards it {(k == -1).float().mean():.4f}, more {(k.abs() > 1).float().mean():.4f}; change {d.square().mean().sqrt():.2e}, mean along the sign {(d * sg).mean():.2e}; odd before {(j[t] & 1).float().mean():.3f} after {(i[t] & 1).float().mean():.3f}')
