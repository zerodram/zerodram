"""The layer of Qwen4 that guesses the token after the next one, in numpy: forwards, and backwards for the importance of every
number. All vectors are in the order of the file of the model."""
import json, warnings
import numpy as np

warnings.filterwarnings('ignore')
np.seterr(all='ignore')
D, B, HD, Q, G, UNIT, RANK, HIDDEN, E, TOP = 2048, 4, 256, 16, 2, 128, 256, 512, 257, 8

sig = lambda x: 1 / (1 + np.exp(-x))
silu = lambda x: x * sig(x)
slope = lambda x, s: s * (1 + x * (1 - s))  # of silu, s = sig(x)
size = lambda x: np.sqrt((x * x).mean(-1, keepdims=True) + 1e-6)
unit = lambda x: x / size(x)


def back(x, g):
    """Gradient of x from that of unit(x)."""
    r = size(x)
    return (g - x * ((g * x).mean(-1, keepdims=True) / (r * r))) / r


def pairs(order):
    """Columns of gate and up for hidden units in some order: 16 gates, then the 16 matching columns of up."""
    x = order.reshape(-1, 16)
    return np.stack([x, x + HIDDEN], 1).ravel()


class Files:
    def __init__(self, path):
        self.place, self.raw = json.load(open(path + '.json')), np.memmap(path, '<u2', 'r')

    def __call__(self, name, *at):
        q = self.place['mtp.' + name]
        x = self.raw[q['at'] // 2:(q['at'] + q['bytes']) // 2].reshape(q['shape'])
        return (np.asarray(x[at] if at else x).astype('u4') << 16).view('f4')


class Gate:
    def __init__(self, files, p, order, shares=True):
        t = lambda k: files(f'{p}{k}.weight')
        four = (np.arange(B)[:, None] * D + order).ravel()
        self.n, down = (1 + t('hc_norm').ravel())[four], t('input_mix_weight_down')
        if shares:
            down = np.concatenate([down, t('block_inject_weight')])
        self.down = np.zeros((B * D, -(-len(down) // 32) * 32), 'f4')
        self.down[:, :len(down)] = down[:, four].T / B
        self.up, self.shares = np.ascontiguousarray(t('input_mix_weight_up')[four].T), shares

    def flat(self, H):
        return unit(H).reshape(len(H), -1) * self.n

    def join(self, f, y):
        return (f * sig(y)).reshape(len(f), B, D).mean(1)

    def ask(self, y):
        return 2 * sig(y[:, RANK:RANK + B])

    def __call__(self, H, keep=None):
        f = self.flat(H)
        y = f @ self.down
        u = silu(y[:, :RANK]) @ self.up
        if keep is not None:
            keep.update(H=H, f=f, y=y, u=u)
        return self.join(f, u), self.ask(y) if self.shares else None

    def back(self, k, gx, gw=None):
        """Gradients of the state, of the outputs of the first matrix and of those of the second."""
        s, v = sig(k['u']), sig(k['y'][:, :RANK])
        g = np.tile(gx, (1, B)) / B
        gu = g * k['f'] * s * (1 - s)
        gy = np.zeros_like(k['y'])
        gy[:, :RANK] = gu @ self.up.T * slope(k['y'][:, :RANK], v)
        if gw is not None:
            w = sig(k['y'][:, RANK:RANK + B])
            gy[:, RANK:RANK + B] = gw * 2 * w * (1 - w)
        g = (g * s + gy @ self.down.T) * self.n
        return back(k['H'], g.reshape(k['H'].shape)), gy, gu


class Net:
    def __init__(self, files, order):
        t = lambda k: files(k + '.weight')
        self.order, a = order, np.arange(32).reshape(-1, 16)
        turned = np.concatenate([np.concatenate([a, a + 32], 1).ravel(), np.arange(64, HD)])
        self.nh, self.ne = (1 + t('pre_fc_norm_hidden')).reshape(B, D)[:, order], (1 + t('pre_fc_norm_embedding'))[order]
        self.F = np.concatenate([t(k)[order][:, order] for k in ('fc_hidden', 'fc_embedding')], 1).T.copy()
        p = 'layers.0.'
        self.first, self.second = (Gate(files, f'{p}{k}_hyper_connection.', order) for k in ('attn', 'mlp'))
        self.last = Gate(files, 'hyper_connection_mixer.', order, False)
        p += 'self_attn.'
        q = t(p + 'q_proj').reshape(Q, 2, HD, D)
        k, v = (t(f'{p}{i}_proj').reshape(G, HD, D) for i in 'kv')
        some = turned[:UNIT]
        index = t(p + 'indexer.index_qk_proj').reshape(-1, UNIT, D)[:, some]
        self.A = np.concatenate([x.reshape(-1, D) for x in (q[:, 0, turned], k[:, turned], v, q[:, 1], index)])[:, order].T.copy()
        self.O = t(p + 'o_proj')[order].T.copy()
        self.qn, self.kn = (1 + t(f'{p}{i}_norm')[turned] for i in 'qk')
        self.iq, self.ik = (1 + t(f'{p}indexer.{i}_layernorm')[some] for i in 'qk')
        p = 'layers.0.mlp.'
        R = np.concatenate([t(p + 'gate'), t(p + 'shared_expert_gate')])[:, order].T
        self.R = np.zeros((D, 288), 'f4')
        self.R[:, :E] = R
        self.files, self.hidden = files, np.tile(np.arange(HIDDEN), (E, 1))

    def m(self, e):
        """Gates and what they multiply [D, 2 hidden]."""
        p = 'layers.0.mlp.'
        x = self.files(p + 'experts.gate_up_proj', e) if e < E - 1 else np.concatenate(
            [self.files(f'{p}shared_expert.{i}_proj.weight') for i in ('gate', 'up')])
        return x[pairs(self.hidden[e])][:, self.order].T.copy()

    def d(self, e):
        p = 'layers.0.mlp.'
        x = self.files(p + 'experts.down_proj', e) if e < E - 1 else self.files(p + 'shared_expert.down_proj.weight')
        return x[self.order][:, self.hidden[e]].T.copy()

    def front(self, H, V):
        """H [T, 4, D]: the states, V [T, D]: vectors of the next tokens -> the inputs of the first matrix [4 T, 2 D]."""
        v = np.repeat((unit(V) * self.ne)[:, None], B, 1)
        return np.concatenate([unit(H) * self.nh, v], 2).reshape(-1, 2 * D)

    @staticmethod
    def turn(x, way=1):
        """x [T, heads, dimensions]: the pairs lie 16 and 16."""
        a = np.arange(len(x))[:, None] / 1e7 ** (np.arange(32) / 32.)
        c, s = (f(a).astype('f4').reshape(-1, 1, 2, 16) for f in (np.cos, np.sin))
        y = x[..., :64].reshape(*x.shape[:-1], 2, 2, 16)
        u, v = y[..., 0, :], y[..., 1, :] * way
        z = np.stack([u * c - v * s, (v * c + u * s) * way], -2).reshape(*x.shape[:-1], 64)
        return np.concatenate([z, x[..., 64:]], -1)

    def split(self, y):
        a = y[:, :(2 * Q + 2 * G) * HD].reshape(len(y), -1, HD)
        return a[:, :Q], a[:, Q:Q + G], a[:, Q + G:Q + 2 * G], a[:, Q + 2 * G:]

    def attention(self, y, keep=None):
        """One text."""
        q, k, v, g = self.split(y)
        T, s = len(y), Q // G
        a, b = self.turn(unit(q) * self.qn).transpose(1, 0, 2), self.turn(unit(k) * self.kn).transpose(1, 2, 0)
        p = a @ np.repeat(b, s, 0) / 16
        p[:, np.triu(np.ones((T, T), bool), 1)] = -np.inf
        p = np.exp(p - p.max(-1, keepdims=True))
        p /= p.sum(-1, keepdims=True)
        o = (p @ np.repeat(v.transpose(1, 0, 2), s, 0)).transpose(1, 0, 2)
        if keep is not None:
            keep.update(q=q, k=k, v=v, g=g, a=a, b=b, p=p, o=o)
        return (o * sig(g)).reshape(T, -1)

    def back_attention(self, k, gx):
        s, T = sig(k['g']), len(gx)
        gx = gx.reshape(T, Q, HD)
        go, gg = (gx * s).transpose(1, 0, 2), gx * k['o'] * s * (1 - s)
        V, n = k['v'].transpose(1, 0, 2), Q // G
        gp = k['p'] * (go @ np.repeat(V, n, 0).transpose(0, 2, 1) - (go * k['o'].transpose(1, 0, 2)).sum(-1, keepdims=True)) / 16
        gv = (k['p'].transpose(0, 2, 1) @ go).reshape(G, n, T, HD).sum(1).transpose(1, 0, 2)
        gq = (gp @ np.repeat(k['b'], n, 0).transpose(0, 2, 1)).transpose(1, 0, 2)
        gk = (gp.transpose(0, 2, 1) @ k['a']).reshape(G, n, T, HD).sum(1).transpose(1, 0, 2)
        gq, gk = back(k['q'], self.turn(gq, -1) * self.qn), back(k['k'], self.turn(gk, -1) * self.kn)
        return np.concatenate([x.reshape(T, -1) for x in (gq, gk, gv, gg)], 1)

    @staticmethod
    def route(y, least=0):
        """Experts [T, 9] and their shares. least: smaller shares do not count."""
        i = np.argsort(-y[:, :E - 1], 1, 'stable')[:, :TOP]
        s = np.take_along_axis(y, i, 1)
        s = np.exp(s - s.max(1, keepdims=True))
        s /= s.sum(1, keepdims=True)
        s[s < least] = 0
        return np.concatenate([i, np.full((len(y), 1), E - 1)], 1), np.concatenate([s, sig(y[:, E - 1:E])], 1).astype('f4')

    @staticmethod
    def back_route(share, g):
        """From gradients of the shares to those of the scores of these experts."""
        s, a = share[:, :TOP], g[:, :TOP]
        x = s * (a - (s * a).sum(1, keepdims=True))
        return np.concatenate([x, g[:, TOP:] * share[:, TOP:] * (1 - share[:, TOP:])], 1)


def groups(idx):
    """Rows and slots of every expert."""
    order = np.argsort(idx.ravel(), kind='stable')
    ends = np.cumsum(np.bincount(idx.ravel(), minlength=E))
    return [divmod(order[a:b], idx.shape[1]) for a, b in zip(np.append(0, ends[:-1]), ends)]


def gated(y):
    a = y.reshape(len(y), -1, 2, 16)
    return (silu(a[:, :, 0]) * a[:, :, 1]).reshape(len(y), -1)
