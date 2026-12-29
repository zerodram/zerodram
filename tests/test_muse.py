"""The converter for Muse Glimmer, with a small model of random weights in the format of the original."""
import importlib.util
import json
import struct
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'large'))
import gptoss
import muse
import synthetic
import zerodram as zd
from zerodram.large import write_large


def original(folder, seed=0, D=128, H=32, G=2, hd=64, M=192, L=5, V=544):
    """Writes a model like that of Meta, without the part for pictures."""
    rng, names, data, at = np.random.default_rng(seed), {}, [], 0

    def put(name, x):
        nonlocal at
        b = (np.asarray(x, '<f4').view('<u4') >> 16).astype('<u2').tobytes()
        names[name] = dict(dtype='BF16', shape=list(x.shape), data_offsets=[at, at + len(b)])
        data.append(b)
        at += len(b)
    noise = lambda size, *s: size * rng.normal(size=s) * np.exp(.3 * rng.normal(size=(*s[:-1], 1)))
    for i in range(L):
        for n, a, b in ('q', H * hd, D), ('k', G * hd, D), ('v', G * hd, D), ('gate', H * hd, D), ('o', D, H * hd), ('g', M, D), ('u', M, D), ('d', D, M):
            put(f'{muse.LAYER}{i}.{muse.MATRICES[n]}.weight', noise(1 / b**.5, a, b))
        for n, name in muse.NORMS.items():  # what a layer adds is smaller than what it gets, or small errors become large ones
            put(f'{muse.LAYER}{i}.{name}.weight', noise(.3, D) - .7 * (n in ('c1', 'c2')))
    put(muse.TOP + 'norm.weight', np.exp(noise(.3, D)))
    put(muse.TOP + 'embed_tokens.weight', noise(.02, V, D))
    put('lm_head.weight', noise(3, V, D))
    head = json.dumps(names).encode()
    (folder / 'model.safetensors').write_bytes(struct.pack('<Q', len(head)) + head + b''.join(data))
    whole = [i % 4 == 3 for i in range(L)]
    (folder / 'config.json').write_text(json.dumps(dict(model_type='muse_glimmer', text_config=dict(
        model_type='muse_glimmer_text', num_attention_heads=H, num_key_value_heads=G, head_dim=hd, num_hidden_layers=L, hidden_size=D,
        intermediate_size=M, vocab_size=V, max_position_embeddings=4096, rms_norm_eps=1e-5, post_norm_eps=1e-8, qk_scale_factor=3.87,
        sliding_window=100, hidden_activation='silu', attention_bias=False, tie_word_embeddings=False, pad_token_id=0,
        output_multiplier=.19611613513818404, final_logit_softcapping=20.0, rope_parameters=dict(rope_theta=500000.0, rope_type='default'),
        layer_types=['full_attention' if x else 'sliding_attention' for x in whole], layer_rope_theta=[0 if x else 500000.0 for x in whole]))))


class Conversion(unittest.TestCase):
    def test_conversion(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            original(folder)
            w = muse.Weights(folder)
            rng = np.random.default_rng(2)
            seen = muse.measure(w, [rng.integers(0, 544, 200) for _ in range(4)])
            m = muse.model(w, Namespace(fine=.005, last=.002, first=.002, cache=8), seen)
            write_large(folder / 'm.zdram', m, (), 1024)
            text = np.random.default_rng(1).integers(0, 544, 300)
            source = muse.Original(w)
            want, = source.run([text])
            with zd.Model(folder / 'm.zdram') as model, model.session(400) as s:
                got = np.concatenate([zd.run([(s, text[a:a + 100])])[0] for a in range(0, 300, 100)])
                a, b = source.scores(want), model.scores(got)
            self.assertLess(np.abs(a).max(), 20)
            far = np.abs(a - b).max(1) / np.abs(a).max(1)
            kl, same = gptoss.compare(a, b)
            print(f'far {np.median(far):.4f}, KL {kl.mean():.4f}, same {same.mean():.3f}')
            self.assertLess(np.median(far), .1)
            self.assertLess(kl.mean(), .1)
            self.assertGreater(same.mean(), .85)
            self.same(w, text, seen)

    def same(self, w, text, seen):
        """Without any rounding the reference of the engine's tests and that of the converter give the same."""
        source = muse.Original(w)
        real, gptoss.grid = gptoss.grid, lambda w, step, threads=4: (w.astype('d'), np.zeros((len(w) // 4, w.shape[1] // 32)), np.ones(w.shape[1]))
        try:
            m = muse.model(w, Namespace(fine=.01, last=.01, first=.01, cache=8), seen)
        finally:
            gptoss.grid = real
        r = synthetic.LargeReference(m)
        r.store = lambda x, bits: x
        r.product = lambda x, w: (x @ w[0]) * w[2] + w[3]
        got, (want,) = r.run(text), source.run([text])
        for a, b in (got * seen['z'][1], want), (np.stack([r.scores(h) for h in got]), source.scores(want)):
            self.assertLess(np.median(np.abs(a - b).max(1) / np.abs(b).max(1)), .001)


@unittest.skipUnless(importlib.util.find_spec('torch') and importlib.util.find_spec('transformers') and
                     importlib.util.find_spec('transformers.models.muse_glimmer'), 'needs torch and transformers with this model')
class Published(unittest.TestCase):
    def test_transformers(self):
        """The reference of the converter gives what the published code gives."""
        import torch
        from transformers.models.muse_glimmer import MuseGlimmerTextConfig, MuseGlimmerTextModel
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            original(folder)
            w = muse.Weights(folder)
            source = muse.Original(w)
            model = MuseGlimmerTextModel._from_config(MuseGlimmerTextConfig(**w.config['text_config']), attn_implementation='eager').float().eval()
            state = {name: torch.tensor(np.ascontiguousarray(w(muse.TOP + name))) for name in model.state_dict()}
            model.load_state_dict(state)
            text = np.random.default_rng(1).integers(0, 544, 300)
            with torch.no_grad():
                want = model(torch.tensor(text)[None], use_cache=False).last_hidden_state[0].float().numpy()
            got, = source.run([text])
            far = np.abs(want - got).max(1) / np.abs(want).max(1)
            print(f'against transformers: median {np.median(far):.1e}, worst {far.max():.1e}')
            self.assertLess(np.median(far), 1e-4)
            self.assertLess(far.max(), .01)


if __name__ == '__main__':
    unittest.main()
