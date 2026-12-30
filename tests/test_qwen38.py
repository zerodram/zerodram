"""The compressor for Qwen3.8-27B on an ordinary processor, with a small model of random weights in the format of the original. The answers of the
original come from the code that everybody uses (transformers), so a mistake of the compressor in reading the original shows. It needs torch and
transformers, which most tests do not need."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import zerodram as zd

LARGE = Path(__file__).resolve().parent.parent / 'large'
TOOL = LARGE / 'qwen38.py'
# The shape of Qwen3.8-27B, smaller: three recurrences and an attention, heads of the same size.
TEXT = dict(vocab_size=544, hidden_size=256, intermediate_size=512, num_hidden_layers=4, num_attention_heads=2, num_key_value_heads=1, head_dim=256,
            hidden_act='silu', max_position_embeddings=4096, rms_norm_eps=1e-6, tie_word_embeddings=False, attention_bias=False,
            linear_conv_kernel_dim=4, linear_key_head_dim=128, linear_value_head_dim=128, linear_num_key_heads=1, linear_num_value_heads=2,
            layer_types=['linear_attention'] * 3 + ['full_attention'],
            rope_parameters=dict(rope_type='default', rope_theta=1e7, partial_rotary_factor=.25, mrope_section=[11, 11, 10], mrope_interleaved=True))
MORE = dict(model_type='qwen3_5_text', attn_output_gate=True, output_gate_type='swish', full_attention_interval=4, partial_rotary_factor=.25,
            mtp_num_hidden_layers=0, mamba_ssm_dtype='float32')  # in the file of the original, not needed by transformers
SIZE = .0016  # GB of the file: about 3.5 bits for each of the 3.3 million weights


def ready():
    if not all(importlib.util.find_spec(m) for m in ('torch', 'safetensors', 'transformers')):
        return False
    try:
        return importlib.util.find_spec('transformers.models.qwen3_5') is not None
    except ModuleNotFoundError:
        return False


def original(folder, seed=0):
    """Writes a small model like Qwen3.8-27B, without the part for pictures. Returns the model of transformers with the same weights."""
    import torch
    from safetensors.torch import save_file
    from transformers.models.qwen3_5 import Qwen3_5ForCausalLM, Qwen3_5TextConfig
    torch.manual_seed(seed)
    model = Qwen3_5ForCausalLM(Qwen3_5TextConfig(**TEXT)).float().eval()
    g = torch.Generator().manual_seed(seed)
    noise = lambda x, size: size * torch.randn(x.shape, generator=g)
    with torch.no_grad():
        for name, x in model.named_parameters():
            module = name.rsplit('.', 2)[-2]
            if name == 'lm_head.weight':
                x.copy_(noise(x, 4 / x.shape[1]**.5))  # shares of the next token that are far from equal
            elif name.endswith('embed_tokens.weight'):
                x.copy_(noise(x, 1))
            elif x.ndim == 2:  # what a layer adds is smaller than what it gets, or small errors become large ones
                x.copy_(noise(x, (.3 if module in ('o_proj', 'out_proj', 'down_proj') else 1) / x.shape[1]**.5))
            elif module == 'norm' and 'linear_attn' in name:
                x.copy_(1 + noise(x, .3))  # used as it is
            elif name.endswith('norm.weight'):
                x.copy_(noise(x, .3))  # these count as 1 + w
        for x in model.parameters():
            x.copy_(x.bfloat16().float())  # as in the file
    weights = {('model.language_model.' + k[6:] if k.startswith('model.') else k): v.bfloat16().contiguous() for k, v in model.state_dict().items()}
    save_file(weights, str(folder / 'model.safetensors'))
    config = dict(architectures=['Qwen3_5ForConditionalGeneration'], model_type='qwen3_5', tie_word_embeddings=False, text_config=TEXT | MORE)
    (folder / 'config.json').write_text(json.dumps(config))
    return model


def compare(p, q):
    """How far the shares of all tokens for scores q are from those for p, and whether the best one is the same."""
    p, q = (x.astype('d') - x.max(1, keepdims=True) for x in (p, q))
    p, q = (x - np.log(np.exp(x).sum(1, keepdims=True)) for x in (p, q))
    return (np.exp(p) * (p - q)).sum(1), p.argmax(1) == q.argmax(1)


@unittest.skipUnless(ready(), 'needs torch, safetensors and transformers with Qwen3.5')
class Compressor(unittest.TestCase):
    def test_all_steps(self):
        import torch
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            model = original(folder)
            rng = np.random.default_rng(3)
            text, own = rng.integers(0, 544, (112, 96)), np.repeat(rng.random((112, 12)) < .6, 8, 1)  # it writes about half of the words itself
            np.savez(folder / 'texts.npz', train=text[:104], test=text[104:], names=['one'] * 4 + ['two'] * 4, own=own[:104], own_test=own[104:])

            def run(*more):
                r = subprocess.run([sys.executable, str(TOOL), *map(str, more)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   env=os.environ | dict(ZERODRAM_LIBRARY=zd.core.library()._name))
                print(r.stdout[-3000:])
                self.assertEqual(r.returncode, 0, more[0])
                return r.stdout
            data = ('--data', folder / 'texts.npz', '--statistics', folder / 's.pt', '--length', 96, '--size', SIZE)
            better = (*data[:3], folder / 'better.pt', *data[4:])
            whole = ('run', folder, *better, '--parts', folder / 'parts', '--few', 40, '--rows', 64, '--every', 2)
            said = [run('statistics', folder, *data, '--work', folder / 'states', '--few', 40),
                    run('measure', folder, *data, '--out', folder / 'better.pt'),
                    run(*whole, '--stop', 2), run(*whole),  # it goes on where it stopped
                    run('join', folder, '--parts', folder / 'parts', '--out', folder / 'm.zdram', '--no-text', '--positions', 1024)]
            self.assertIn('times what was expected', said[1])
            self.assertIn('stopped before layer 2', said[2])
            self.assertIn('goes on with layer 2', said[3])
            size = (folder / 'm.zdram').stat().st_size
            print(f'{size} bytes, {size / (SIZE * 1e9):.3f} times the size that was asked for')
            self.assertLess(abs(size / (SIZE * 1e9) - 1), .15)
            expected = float(re.search(r'all others +KL ([0-9.]+)', said[3])[1])  # what the compressor says about the same texts
            with torch.no_grad():
                want = [model(input_ids=torch.as_tensor(t)[None].long()).logits[0].double().numpy() for t in text[104:]]
            kl, same = [], []
            with zd.Model(folder / 'm.zdram') as m:
                for ids, its, w in zip(text[104:], own[104:], want):
                    with m.session(200) as s:
                        far, agree = compare(w, m.scores(zd.run([(s, ids)])[0]))
                    kl.append(far[:-1][its[1:]].mean())
                    same.append(agree[:-1][its[1:]].mean())
            print(f'KL {np.mean(kl):.4f}, expected {expected:.4f}, same first choice {np.mean(same):.3f}')
            self.assertLess(expected, .3)
            self.assertLess(abs(np.mean(kl) / expected - 1), .25)


if __name__ == '__main__':
    unittest.main()
