"""The model reads a picture of a known text: how surprised is it by the text? Vectors come from score.vectors(name, picture)."""
import os
import sys, time, json, numpy as np, zerodram as zd
S = os.environ['S']; X = S + '/t/eye/text/'; order = np.load(S + '/t/mtpq/order.npy'); TEXT = json.load(open(X + 'texts.json'))
class Reader:
    def __init__(self, flags=64):
        zd.power('auto'); self.m = m = zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 8, flags, int(8.59e9)); self.enc = enc = lambda x, special=False: [int(i) for i in m.encode(x, special)]
        plain = [int(i) for i in m.chat([dict(role='user', content='QQQ')])]; mark = enc('QQQ'); at = next(i for i in range(len(plain)) if plain[i:i + len(mark)] == mark)
        self.a, self.b = plain[:at] + enc('<|vision_start|>', True), enc('<|vision_end|>', True) + enc('Transcribe the text in this picture exactly, line by line, without anything else.') + plain[at + len(mark):]
    def surprise(self, v, rows, cols, text):
        m = self.m; ids = self.a + ([int(i) for i in m.picture(v[:, order], rows, cols).ids] if v is not None else []) + self.b; t = self.enc(text); s = m.session(len(ids) + len(t) + 8); h = [s.append(ids)]; out = []
        for i in range(0, len(t), 32):
            y = zd.run([(s, t[i:i + 32])])[0]; h.extend(y)
        for k, x in zip(t, h):
            z = np.asarray(m.scores(x), 'f8').ravel(); z -= z.max(); out.append(float(np.log(np.exp(z).sum()) - z[k]))
        s.close(); return np.array(out)
