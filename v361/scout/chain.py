"""Right guesses with the hidden numbers brought to size branch by branch, and of a second guess that follows the first."""
import os, sys, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/big/next/python', S + '/t/mtpq']
import zerodram as zd, mtp
from mtp import t, sig, silu, unit, gate, experts, turn
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 4, 1, int(5e9)); D = 2048
order = np.load('order.npy'); back = np.argsort(order); w = np.fromfile('w.f32', 'f4').reshape(4, D); n0 = 1 + (np.fromfile('norm.bin', 'u2').astype('u4') << 16).view('f4').reshape(4, D); scale = (w / n0[:, order]).mean(0)
def head(y):
    x = np.ascontiguousarray(y[:, order] * 4 * scale, 'f4'); o = [m.select(x[a:a + 64], 8) for a in range(0, len(x), 64)]; return [np.concatenate(v) for v in zip(*o)]
def start(E, H):
    e = unit(E) * (1 + t('pre_fc_norm_embedding.weight')) @ t('fc_embedding.weight').T
    return (unit(H).reshape(len(H), -1) * (1 + t('pre_fc_norm_hidden.weight'))).reshape(H.shape) @ t('fc_hidden.weight').T + e[:, None]
def parts(x, first=0):
    T = len(x); p = 'layers.0.self_attn.'; a = (x @ t(p + 'q_proj.weight').T).reshape(T, 16, 2, 256); q, g = a[:, :, 0], a[:, :, 1]
    k, v = ((x @ t(p + i + '_proj.weight').T).reshape(T, 2, 256) for i in 'kv')
    def tn(y):
        z = np.zeros((first + T, *y.shape[1:]), 'f4'); z[first:] = y; return turn(z)[first:]
    return tn(unit(q) * (1 + t(p + 'q_norm.weight'))), tn(unit(k) * (1 + t(p + 'k_norm.weight'))), v, g
def look(mine, past=None):
    """past: keys and values of the true rows; row i then sees those up to i, and its own"""
    q, k, v, g = mine; T = len(q); K, V = (k, v) if past is None else past; out = np.empty((T, 16, 256), 'f4')
    far = np.arange(T)[:, None] - np.arange(len(K))
    for h in range(16):
        s = q[:, h] @ K[:, h // 8].T / 16; s[far < 0] = -np.inf; u = V[:, h // 8]
        if past is not None: s = np.concatenate([s, (q[:, h] * k[:, h // 8]).sum(1, keepdims=True) / 16], 1)
        s = np.exp(s - s.max(-1, keepdims=True)); s /= s.sum(-1, keepdims=True)
        out[:, h] = s @ u if past is None else s[:, :-1] @ u + s[:, -1:] * v[:, h // 8]
    return (out * sig(g)).reshape(T, -1) @ t('layers.0.self_attn.o_proj.weight').T
def run(h, past=None, first=0):
    p = 'layers.0.'; x, w1 = gate(p + 'attn_hyper_connection.', h); mine = parts(x, first); h = h + look(mine, past)[:, None] * w1[..., None]
    z, w1 = gate(p + 'mlp_hyper_connection.', h); o, i = experts(z); h = h + o[:, None] * w1[..., None]
    return gate('hyper_connection_mixer.', h, False)[0], h, mine
if __name__ == '__main__':
    al = []
    for name in ('foto', 'code', 'tabella', 'story', 'riassunto'):
        k = np.fromfile(f't-{name}.i32', 'i4'); P = len(np.fromfile(f'p-{name}.i32', 'i4')); H = np.fromfile(f's-{name}.f32', 'f4').reshape(-1, 4, D)[..., back]; E = np.fromfile(f'e-{name}.f32', 'f4').reshape(-1, D)[:, back]
        T = min(len(H), len(E), len(k)); H, E = H[:T], E[:T]; want = k[2:]
        y, h2, mine = run(start(E[1:], H[:-1])); ids, s = head(y); n = len(want); r = np.arange(n) + 2 >= P + 1; q = np.exp(s - s.max(1, keepdims=True)); q = (q[:, 0] / q.sum(1))[:n]
        ok = ids[:n, 0] == want
        # a second guess after the first one, where that was right: its row has the state of the first guess and the vector of its word
        L = n - 1; y2, _, _ = run(start(E[2:2 + L], h2[:L]), (mine[1][:L], mine[2][:L]), 1); i2, s2 = head(y2); w2 = k[3:3 + L]; ok2 = i2[:, 0] == w2; f = ok[:L] & r[:L]
        q2 = np.exp(s2 - s2.max(1, keepdims=True)); q2 = q2[:, 0] / q2.sum(1)
        al.append((ok[r].mean(), ok2[f].mean())); np.savez(f'g2-{name}.npz', ids=ids[:n], s=s[:n], want=want, r=r, q=q, ok=ok, ok2=ok2, q2=q2, P=P)
        print(f'{name:10} right {ok[r].mean():.3f}, among four {np.mean((ids[:n][r, :4] == want[r][:, None]).any(1)):.3f}, chance {q[r].mean():.3f}; the second right after a right first {ok2[f].mean():.3f}, chance {q2[f].mean():.3f}', flush=True)
    print('mean', np.round(np.mean(al, 0), 3))
