"""The compressor for MiniCPM5 on an ordinary processor, with a small model of random weights in the format of the original. It needs torch, which most
tests do not need."""
import importlib.util
import json
import os
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import test_flash
import zerodram as zd

TOOL = Path(__file__).resolve().parent.parent / 'large' / 'minicpm.py'
SHAPE = dict(model_type='minicpm5_moe', hidden_act='silu', hidden_size=128, intermediate_size=256, max_position_embeddings=4096, num_attention_heads=8,
             num_hidden_layers=4, num_key_value_heads=2, rms_norm_eps=1e-6, rope_scaling=None, rope_theta=5000000, tie_word_embeddings=False,
             vocab_size=544, head_dim=64, moe_intermediate_size=64, n_routed_experts=32, n_shared_experts=1, num_experts_per_tok=4,
             first_k_dense_replace=1, routed_scaling_factor=3.66, use_gated_attention=True)
STEPS = '--step', 1e-4, '--dense', .5, '--table', 1e-4  # small ones for all parts, so nearly nothing is lost
softmax = lambda x: (e := np.exp(x - x.max(-1, keepdims=True))) / e.sum(-1, keepdims=True)
sigmoid = lambda x: 1 / (1 + np.exp(-x))


def save(folder, w, config, exact=lambda name: False):
    """Writes these weights with 16 bits, but not those that are exact. Returns them as they are in the file."""
    names, data, at, out = {}, [], 0, {}
    for name, x in w.items():
        x = np.ascontiguousarray(x, '<f4')
        b = x if exact(name) else (x.view('<u4') >> 16).astype('<u2')
        names[name] = dict(dtype='F32' if exact(name) else 'BF16', shape=list(x.shape), data_offsets=[at, at + b.nbytes])
        out[name] = x if exact(name) else (b.astype('<u4') << 16).view('<f4')
        data.append(b.tobytes())
        at += b.nbytes
    head = json.dumps(names).encode()
    (folder / 'model.safetensors').write_bytes(struct.pack('<Q', len(head)) + head + b''.join(data))
    (folder / 'config.json').write_text(json.dumps(config))
    return out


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
            units(p + f'mlp.experts.{e}.', c['moe_intermediate_size'], .15)
        units(p + 'mlp.shared_experts.', c['moe_intermediate_size'], .3)
        w[p + 'mlp.gate.weight'], w[p + 'mlp.gate.e_score_correction_bias'] = noise(1 / D**.5, E, D), noise(.1, E)
    w['model.norm.weight'], w['model.embed_tokens.weight'] = np.exp(noise(.2, D)), noise(.5, c['vocab_size'], D)
    w['lm_head.weight'] = noise(.1, c['vocab_size'], D)
    return save(folder, w, c, lambda name: 'correction_bias' in name)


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
            rng = np.random.default_rng(3)
            text, own = rng.integers(0, 544, (104, 96)), np.repeat(rng.random((104, 12)) < .6, 8, 1)  # it writes about half of the words itself
            np.savez(folder / 'texts.npz', train=text[:96], test=text[96:], names=['one'] * 4 + ['two'] * 4, kinds=['a', 'b'] * 48, own=own[:96], own_test=own[96:])
            run = lambda *more: subprocess.run([sys.executable, TOOL, *map(str, more)], check=True, stdout=subprocess.PIPE, text=True,
                                               env=os.environ | dict(ZERODRAM_LIBRARY=zd.core.library()._name)).stdout
            data = '--data', folder / 'texts.npz', '--statistics', folder / 's.pt', '--length', 96
            run('statistics', folder, *data, '--rows', 32)
            whole = ('run', folder, *data, '--rows', 64, '--parts', folder / 'parts', *STEPS, '--cache', 8, '--prior', 16, '--every', 3, '--states',
                     folder / 'states.pt')
            said = run(*whole)
            print(said)
            # One that was interrupted goes on, and writes the same files.
            files = {path.name: path.read_bytes() for path in (folder / 'parts').iterdir()}
            for path in (folder / 'parts').glob('3.*'):
                path.unlink()
            self.assertIn('goes on with layer 3', run(*whole))
            self.assertEqual(files, {path.name: path.read_bytes() for path in (folder / 'parts').iterdir()})
            run('join', folder, '--parts', folder / 'parts', '--out', folder / 'm.zdram', '--positions', 1024)
            again = run('compare', folder, *data[:2], '--length', 96, '--file', folder / 'm.zdram')
            print(again)
            kl = []
            with zd.Model(folder / 'm.zdram') as model:
                for ids, its in zip(text[96:], own[96:]):
                    with model.session(200) as s:
                        kl.append(divergence(reference(w, ids), model.scores(zd.run([(s, ids)])[0]))[:-1][its[1:]])
            kl = np.concatenate(kl)
            expected, other = (float(re.search(r'all +KL ([0-9.]+)', x)[1]) for x in (said, again))
            print(f'KL {np.mean(kl):.4f}, the compressor said {expected:.4f}, and with the engine {other:.4f}')
            self.assertLess(np.mean(kl), .1)
            self.assertLess(abs(np.mean(kl) / expected - 1), .2)
            self.assertLess(abs(np.mean(kl) / other - 1), .1)
            self.guesses(folder, w, text[-1])

    def guesses(self, folder, w, text):
        """The network that guesses, with layers that add nearly nothing: so its states are its last norm of what goes in. The words have other numbers in the
        file, as with the real vocabulary. The scores in the engine are those that the original table gives for these states."""
        import torch
        network, new = test_flash.Sparks(1, 128, after=[0, 2], vocab=544, size=1e-3), np.random.default_rng(4).permutation(544)
        (folder / 'net').mkdir()
        n = save(folder / 'net', {k: v.numpy() for k, v in network.t.items()}, network.config)
        for name in 'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja':
            (folder / name).write_text('{}')

        def run(tool, *more):
            with mock.patch('zerodram.text.from_minicpm', lambda *_: (None, new)), mock.patch.object(sys, 'argv', [tool, *map(str, more)]):
                runpy.run_path(str(TOOL.with_name(tool)), run_name='__main__')
        try:
            run('minicpm.py', 'join', folder, '--parts', folder / 'parts', '--out', folder / 'n.zdram', '--positions', 1024)
            run('spark.py', folder / 'n.zdram', folder / 'net', folder / 's.pt', folder / 'texts.npz', folder / 'n.scout', folder, '--rows', 32, '--places', 200)
        finally:
            torch.set_grad_enabled(True)
        table = w['model.embed_tokens.weight']
        h = np.stack([table[text[80]]] + [table[network.config['mask_token_id']]] * 6)
        want = h / np.sqrt((h * h).mean(1, keepdims=True) + 1e-6) * n['norm.weight'] @ w['lm_head.weight'].T
        with zd.Model(folder / 'n.zdram') as model, model.session(200) as s:
            model.flare(folder / 'n.scout')
            s.append(new[text[:80]])
            word, score = model.select(s.ahead(new[text[80]], 7), 16)
        true = np.take_along_axis(want, np.argsort(new)[word], 1)
        print(f'scores of the guesses: {np.abs(score - true).max():.4f} away, they spread by {want.std():.4f}. The first ones are {(want.max(1) - true[:, 0]).max():.4f} below the best')
        self.assertLess(np.abs(score - true).max(), .1 * want.std())
        self.assertLess((want.max(1) - true[:, 0]).max(), .1 * want.std())  # not always the best word itself: six of the seven rows are the same, and two words can be nearly as good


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
