"""Compresses MiniCPM5-15B-A2.5B on a GPU. The commands and most options are those of compress.py, see README.md.

    minicpm.py statistics MODEL --data TEXTS.npz --statistics FILE.pt --rows 64
    minicpm.py run MODEL --data TEXTS.npz --statistics FILE.pt --parts FOLDER
    minicpm.py join MODEL --parts FOLDER --out FILE.zdram
    minicpm.py compare MODEL --data TEXTS.npz --file FILE.zdram

MODEL is a folder with the original weights, TEXTS.npz comes from minicpm_texts.py. What is different from the Qwen3 family:
- Every expert has a sigmoid, not a part of a softmax. A bias that a layer adds decides with it which experts are asked, but does not change their shares.
- One more expert of every layer is asked for all tokens. Here it is the last one.
- There are no norms of queries and keys, and what comes out of the heads is multiplied with a sigmoid of further outputs of the first matrix.
- The first layer has no experts. In the file its hidden units are sixteen experts that are asked for all tokens."""
import os

import numpy as np
import torch

import compress
from compress import dev
from zerodram.large import GATED, RAW, SIGMOIDS


class Files(compress.Files):
    def __init__(self, path):
        super().__init__(path)
        c = self.config
        if (c['model_type'] != 'minicpm5_moe' or c.get('rope_scaling') or c['n_shared_experts'] != 1 or not c['use_gated_attention'] or
                c['intermediate_size'] != c['moe_intermediate_size'] * c['num_experts_per_tok']):
            raise ValueError('not the shape of MiniCPM5-15B-A2.5B')
        # with the expert that is always asked
        self.config = c | dict(num_experts=c['n_routed_experts'] + 1, num_experts_per_tok=c['num_experts_per_tok'] + 1)

    def net(self, T):
        return Net(self.config, T)

    def layer(self, i):
        return Layer(self, i)

    def text(self):
        if not os.path.exists(f'{self.path}/tokenizer.json'):  # the small models of tests
            return None, None
        from zerodram.text import from_minicpm
        return from_minicpm(f'{self.path}/tokenizer.json')


class Layer(compress.Layer):
    def __init__(self, files, i):
        p, c = f'model.layers.{i}.', files.config
        t = lambda name: files(p + name + '.weight', 'cpu')
        # 128 numbers for the query of a head, 128 for its gates, and so on
        q, g = t('self_attn.q_proj').unflatten(0, (c['num_attention_heads'], 2, -1)).unbind(1)
        self.A = torch.cat([q.flatten(0, 1), t('self_attn.k_proj'), t('self_attn.v_proj'), g.flatten(0, 1)]).T.contiguous()
        self.O = t('self_attn.o_proj').T.contiguous()
        self.n1, self.n2 = t('input_layernorm'), t('post_attention_layernorm')
        self.qn = self.kn = self.R = self.bias = None
        parts = ['mlp.']
        if p + 'mlp.gate.weight' in files:
            self.R, self.bias = t('mlp.gate').T.contiguous(), files(p + 'mlp.gate.e_score_correction_bias', 'cpu').float()
            parts = [f'mlp.experts.{e}.' for e in range(c['n_routed_experts'])] + ['mlp.shared_experts.']
        one = t(parts[0] + 'gate_proj')
        h, D = one.shape
        self.M = torch.empty(len(parts), 2 * h, D, dtype=one.dtype)
        self.D = torch.empty(len(parts), D, h, dtype=one.dtype)

        def read(e):
            files(p + parts[e] + 'gate_proj.weight', self.M[e, :h])
            files(p + parts[e] + 'up_proj.weight', self.M[e, h:])
            files(p + parts[e] + 'down_proj.weight', self.D[e])
        list(files.pool.map(read, range(len(parts))))

    def cuda(self, net):
        super().cuda(net)
        net.bias = None if self.bias is None else self.bias.to(dev)  # layers come one after the other
        return self


class Net(compress.Net):
    def __init__(self, c, T):
        super().__init__(c, T)
        self.scale, self.bias = c['routed_scaling_factor'], None
        self.cut.append(self.H * self.HD)
        self.more = dict(ways=RAW | GATED | SIGMOIDS, muse=dict(scale=self.scale), top=self.top - 1, count=self.E - 1)

    def split(self, Y, L):
        part = lambda x, n: x.view(-1, self.T, n, self.HD).transpose(1, 2)
        q, k, v, g = Y.split(self.cut, -1)
        return self.turn(part(q, self.H)), self.turn(part(k, self.G)), part(v, self.G), g

    def attend(self, q, k, v, g):
        return super().attend(q, k, v) * g.sigmoid()

    def route(self, logits):
        s = logits.sigmoid()
        i = (s + self.bias).topk(self.top - 1, -1)[1]
        s = s.gather(1, i)
        s = s / s.sum(1, keepdim=True) * self.scale
        return torch.cat([i, torch.full_like(i[:, :1], self.E - 1)], 1), torch.cat([s, torch.ones_like(s[:, :1])], 1)

    def student(self, logits):
        i, s = self.route(logits)
        out = s < self.share * self.scale
        out[:, -1] = False
        return i.masked_fill(out, self.E), s.masked_fill(out, 0.)

    def packed(self, L, record, experts):
        if L.R is not None:
            return record | dict(bias=L.bias.numpy()), experts
        # The first layer. Its hidden units become experts with equal shares, scale / top, and all others are empty.
        ((gate, gkind, gscale, gbias), (down, dkind, dscale, dbias), zero), = experts
        E, top, (D, w), out = self.E - 1, self.top - 1, gate.shape, []
        w, up = w // top, top / self.scale
        h = w // 2
        for e in range(top):
            a, b = slice(w * e, w * (e + 1)), slice(h * e, h * (e + 1))
            out.append(((gate[:, a], gkind[:, a.start // 32:a.stop // 32], gscale[a], gbias[a]),
                        (down[b], dkind[b.start // 4:b.stop // 4], dscale * up, dbias * up * (e == 0)), zero[b]))
        empty = lambda k, n: (np.zeros((k, n), 'i2'), np.zeros((k // 4, n // 32), 'u1'), np.ones(n, 'f'), np.zeros(n, 'f'))
        out += [(empty(D, w), empty(h, D), np.zeros(h, 'f'))] * (E + 1 - top)
        first = np.arange(E) < top
        return record | dict(m=record['m'] + [empty(D, E)], bias=np.where(first, 1, -1).astype('f'), often=np.append(first, True).astype('f'),
                             up=np.ones((E + 1, w), 'f')), out


if __name__ == '__main__':
    compress.main(Files, __doc__, rows=256, more=0, share=0, positions=131072, name='MiniCPM5-15B-A2.5B', license='apache-2.0',
                  origin='https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B')
