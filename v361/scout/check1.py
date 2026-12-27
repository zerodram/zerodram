import os, sys, time, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/pred', S + '/t/mtpq']
from net import *; from data import *; import mtp
order = np.load(S + '/t/mtpq/order.npy'); back_ = np.argsort(order); n = Net(Files(S + '/t/mtp/mtp.bin'), order)
H, V, k, P = text(*ANSWERS[0]); H, V = H[:200], V[:200]
def forward(H, V):
    h = (n.front(H, V) @ n.F).reshape(-1, B, D); x, w = n.first(h); h = h + (n.attention(x @ n.A) @ n.O)[:, None] * w[..., None]
    z, w = n.second(h); i, s = n.route(z @ n.R); f = np.zeros_like(z)
    for e, (r, c) in enumerate(groups(i)):
        if len(r): f[r] += gated(z[r] @ n.m(e)) @ n.d(e) * s[r, c][:, None]
    return n.last(h + f[:, None] * w[..., None])[0]
t = time.time(); y = forward(H, V); print('forward', round(time.time() - t, 2), 's')
from chain import start, run
y2 = run(start(V[:, back_], H[..., back_]))[0][:, order]
print('the same as the reference:', np.abs(y - y2).max() / np.abs(y2).std())
