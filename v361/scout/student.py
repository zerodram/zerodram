"""The rounded predictor in numpy, from the pickle of convert.py."""
import os, sys, pickle, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/t/pred', S + '/t/zl4', S + '/big/next/python']
from net import *
from convert import codes
class Student:
    def __init__(self, path, net):
        self.m = m = pickle.load(open(path, 'rb')); self.net = net
        self.net.qn, self.net.kn, self.net.iq, self.net.ik = m['nq'][0], m['nk'][0], m['iq'], m['ik']
    def mul(self, x, p):
        q, kind, c, b = p; return (codes(x) @ (q * c) + b).astype('f4')
    def gate(self, Y, k, shares=True):
        m = self.m; u = unit(Y); y = self.mul((u.reshape(len(u), -1) * m['n' + k] - m['z' + k]), m['down' + k])
        g = self.mul(silu(y[:, :RANK]), m['up' + k]); e = 1 / (1 + np.exp(-g))
        x = (u * m['w' + k].reshape(4, D) * e.reshape(-1, 4, D)).sum(1)
        return x - m['s' + k] if shares else x, 2 / (1 + np.exp(-y[:, RANK:RANK + 4])) if shares else None
    def __call__(self, H, V):
        m = self.m; v = self.mul(unit(V) * m['ne'] - m['ze'], m['front'][1])
        Y = np.stack([self.mul(unit(H[:, k:k + 1])[:, 0] * m['nh'].reshape(4, D)[k] - m['zh'], m['front'][0]) + v for k in range(4)], 1)
        self.start = Y; x, w = self.gate(Y, '1'); at = self.mul(x, m['main']); o = self.net.attention(at)
        Y = Y + self.mul(o * m['ao'] - m['zo'], m['out'])[:, None] * w[..., None]; self.middle = Y
        z, w = self.gate(Y, '2'); i, g = self.net.route(self.mul(z, m['router']), .07); r = np.zeros_like(z)
        for e, (rows, c) in enumerate(groups(i)):
            if len(rows):
                a, b, mean = m['experts'][e]; r[rows] += self.mul(gated(self.mul(z[rows], a)) - mean, b) * g[rows, c][:, None]
        Y = Y + r[:, None] * w[..., None]; self.end = Y
        return self.gate(Y, '0', False)[0]
