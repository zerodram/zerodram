"""The compressor for MiniCPM5 on an ordinary processor, with a small model of random weights in the format of the original. It needs torch, which most
tests do not need."""
import importlib.util
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import zerodram as zd

TOOL = Path(__file__).resolve().parent.parent / 'large' / 'minicpm.py'
SHAPE = dict(model_type='minicpm5_moe', hidden_act='silu', hidden_size=128, intermediate_size=256, max_position_embeddings=4096, num_attention_heads=8,
             num_hidden_layers=4, num_key_value_heads=2, rms_norm_eps=1e-6, rope_scaling=None, rope_theta=5000000, tie_word_embeddings=False,
             vocab_size=544, head_dim=64, moe_intermediate_size=64, n_routed_experts=32, n_shared_experts=1, num_experts_per_tok=4,
             first_k_dense_replace=1, routed_scaling_factor=3.66, use_gated_attention=True)
# About seven bits for every part. With finer steps the largest weights would be cut off: that is only right for very few of them.
STEPS = '--step', 1e-3, '--dense', .05, '--table', 3e-4
softmax = lambda x: (e := np.exp(x - x.max(-1, keepdims=True))) / e.sum(-1, keepdims=True)
sigmoid = lambda x: 1 / (1 + np.exp(-x))


def original(folder, seed=0, c=SHAPE):
    """Writes a model like that of OpenBMB. Returns its weights."""
    rng, w = np.random.default_rng(seed), {}
    D, H, G, hd, E = (c[k] for k in ('hidden_size', 'num_attention_heads', 'num_key_value_heads', 'head_dim', 'n_routed_experts'))
    noise = lambda size, *s: size * rng.normal(size=s) * np.exp(.3 * rng.normal(size=(*s[:-1], 1)))

    def units(p, h, size):
        w[p + 'gate_proj.weight'], w[p + 'up_proj.weight'] = noise(1.5 / D**.5, h, D), noise(1.5 / D**.5, h, D)
        w[p + 'down_proj.weight'] = noise(size / h**.5, D, h)
    for i in range(c['num_hidden_layers']):
        p = f'model.layers.{i}.'
        for n, a, b, size in ('q', 2 * H * hd, D, 1), ('k', G * hd, D, 1), ('v', G * hd, D, 1), ('o', D, H * hd, .3):
            w[p + f'self_attn.{n}_proj.weight'] = noise(size / b**.5, a, b)
        w[p + 'input_layernorm.weight'], w[p + 'post_attention_layernorm.weight'] = (np.exp(noise(.2, D)) for _ in 'ab')
        if i < c['first_k_dense_replace']:
            units(p + 'mlp.', c['intermediate_size'], .3)
            continue
        for e in range(E):
            units(p + f'mlp.experts.{e}.', c['moe_intermediate_size'], .5)
        units(p + 'mlp.shared_experts.', c['moe_intermediate_size'], .3)
        w[p + 'mlp.gate.weight'], w[p + 'mlp.gate.e_score_correction_bias'] = noise(1 / D**.5, E, D), noise(.1, E)
    w['model.norm.weight'], w['model.embed_tokens.weight'] = np.exp(noise(.2, D)), noise(.5, c['vocab_size'], D)
    w['lm_head.weight'] = noise(.2, c['vocab_size'], D)
    names, data, at = {}, [], 0
    for name, x in w.items():
        exact = 'correction_bias' in name
        b = np.asarray(x, '<f4').tobytes() if exact else (np.asarray(x, '<f4').view('<u4') >> 16).astype('<u2').tobytes()
        names[name] = dict(dtype='F32' if exact else 'BF16', shape=list(x.shape), data_offsets=[at, at + len(b)])
        w[name] = np.frombuffer(b, '<f4').reshape(x.shape) if exact else (np.frombuffer(b, '<u2').astype('<u4') << 16).view('<f4').reshape(x.shape)
        data.append(b)
        at += len(b)
    head = json.dumps(names).encode()
    (folder / 'model.safetensors').write_bytes(struct.pack('<Q', len(head)) + head + b''.join(data))
    (folder / 'config.json').write_text(json.dumps(c))
    return w


def reference(w, ids, c=SHAPE):
    """The scores for a text [tokens, vocabulary], calculated as the published code does it."""
    H, G, hd, T = c['num_attention_heads'], c['num_key_value_heads'], c['head_dim'], len(ids)
    unit = lambda x: x / np.sqrt((x * x).mean(-1, keepdims=True) + c['rms_norm_eps'])
    turn = np.arange(T)[:, None, None] * float(c['rope_theta'])**(-np.arange(0, hd, 2) / hd)

    def rope(x):
        a, b = np.split(x, 2, -1)
        return np.concatenate([a * np.cos(turn) - b * np.sin(turn), b * np.cos(turn) + a * np.sin(turn)], -1)

    def units(p, x):
        t = lambda n: w[f'{p}{n}_proj.weight'].T
        g = x @ t('gate')
        return (g * sigmoid(g) * (x @ t('up'))) @ t('down')
    x = w['model.embed_tokens.weight'][ids].astype('d')
    for i in range(c['num_hidden_layers']):
        p = f'model.layers.{i}.'
        z, t = unit(x) * w[p + 'input_layernorm.weight'], lambda n: w[p + f'self_attn.{n}_proj.weight'].T
        q, gate = np.split((z @ t('q')).reshape(T, H, 2 * hd), 2, -1)
        k, v = (np.repeat(y, H // G, 1) for y in (rope((z @ t('k')).reshape(T, G, hd)), (z @ t('v')).reshape(T, G, hd)))
        score = np.where(np.tri(T, dtype=bool), np.einsum('ahd,bhd->hab', rope(q), k) / hd**.5, -np.inf)
        y = np.einsum('hab,bhd->ahd', softmax(score), v) * sigmoid(gate)
        x = x + y.reshape(T, -1) @ t('o')
        z = unit(x) * w[p + 'post_attention_layernorm.weight']
        if p + 'mlp.gate.weight' not in w:
            x = x + units(p + 'mlp.', z)
            continue
        s = sigmoid(z @ w[p + 'mlp.gate.weight'].T)
        best = np.argsort(-(s + w[p + 'mlp.gate.e_score_correction_bias']), 1, 'stable')[:, :c['num_experts_per_tok']]
        share = np.take_along_axis(s, best, 1)
        share = share / share.sum(1, keepdims=True) * c['routed_scaling_factor']
        out = units(p + 'mlp.shared_experts.', z)
        for e in range(c['n_routed_experts']):
            row, slot = np.nonzero(best == e)
            out[row] += units(p + f'mlp.experts.{e}.', z[row]) * share[row, slot, None]
        x = x + out
    return unit(x) * w['model.norm.weight'] @ w['lm_head.weight'].T


def divergence(a, b):
    p, q = (np.log(softmax(x)) for x in (a, b))
    return (np.exp(p) * (p - q)).sum(1)


@unittest.skipUnless(importlib.util.find_spec('torch') and importlib.util.find_spec('safetensors'), 'needs torch and safetensors')
class Compressor(unittest.TestCase):
    def test_all_steps(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            w = original(folder)
            text = np.random.default_rng(3).integers(0, 544, (104, 96))
            np.savez(folder / 'texts.npz', train=text[:96], test=text[96:], names=['one'] * 4 + ['two'] * 4, kinds=['a', 'b'] * 48)
            run = lambda *more: subprocess.run([sys.executable, TOOL, *map(str, more)], check=True, stdout=subprocess.PIPE, text=True,
                                               env=os.environ | dict(ZERODRAM_LIBRARY=zd.core.library()._name)).stdout
            data = '--data', folder / 'texts.npz', '--statistics', folder / 's.pt', '--length', 96
            run('statistics', folder, *data, '--rows', 32)
            said = run('run', folder, *data, '--rows', 64, '--parts', folder / 'parts', *STEPS, '--cache', 8, '--prior', 16)
            print(said)
            run('join', folder, '--parts', folder / 'parts', '--out', folder / 'm.zdram', '--positions', 1024)
            again = run('compare', folder, *data[:2], '--length', 96, '--file', folder / 'm.zdram')
            print(again)
            kl = []
            with zd.Model(folder / 'm.zdram') as model:
                for ids in text[96:]:
                    with model.session(200) as s:
                        kl.append(divergence(reference(w, ids), model.scores(zd.run([(s, ids)])[0])).mean())
            expected, other = (float(re.search(r'all +KL ([0-9.]+)', x)[1]) for x in (said, again))
            print(f'KL {np.mean(kl):.4f}, the compressor said {expected:.4f}, and with the engine {other:.4f}')
            self.assertLess(np.mean(kl), .1)
            self.assertLess(abs(np.mean(kl) / expected - 1), .2)
            self.assertLess(abs(np.mean(kl) / other - 1), .1)


@unittest.skipUnless(importlib.util.find_spec('torch') and importlib.util.find_spec('transformers') and
                     importlib.util.find_spec('transformers.models.minicpm5_moe'), 'needs torch and transformers with this model')
class Published(unittest.TestCase):
    def test_transformers(self):
        """The reference gives what the published code gives."""
        import torch
        from transformers import AutoModelForCausalLM
        with tempfile.TemporaryDirectory() as d:
            w = original(Path(d))
            model, ids = AutoModelForCausalLM.from_pretrained(d, dtype=torch.float32).eval(), np.random.default_rng(1).integers(0, 544, 200)
            with torch.no_grad():
                want = model(torch.tensor(ids)[None], use_cache=False).logits[0].double().numpy()
            got = reference(w, ids)
            far = np.abs(want - got).max(1) / np.abs(want).max(1)
            print(f'against transformers: median {np.median(far):.1e}, worst {far.max():.1e}')
            self.assertLess(np.median(far), 1e-4)
            self.assertLess(far.max(), .01)


if __name__ == '__main__':
    unittest.main()
