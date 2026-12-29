"""The compressor for Muse Glimmer on an ordinary processor, with a small model of random weights, and a network that guesses words for it. It needs torch,
which most tests do not need."""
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

import test_flash
import test_muse
import zerodram as zd
from test_muse import gptoss, muse

TOOL = Path(muse.__file__).with_name('glimmer.py')


@unittest.skipUnless(importlib.util.find_spec('torch') and importlib.util.find_spec('safetensors'), 'needs torch and safetensors')
class Compressor(unittest.TestCase):
    def test_own_words(self):
        """What the model itself writes gets a sign, also if its turn has several messages. The answers before these words count."""
        from compress import OWN, signed, weights
        begin, end, name, other = range(1, 5)
        text = [begin, other, 7, 8, end, begin, name, 9, begin, name, 10, end, 13, begin, other, 11, end, begin, name, 12]
        got = signed(text, begin, end, lambda t, i: i + 2 if t[i + 1] == name else None)
        self.assertEqual([x & (OWN - 1) for x in got], text)
        self.assertEqual([i for i, x in enumerate(got) if x >= OWN], [7, 8, 9, 10, 11, 19])
        self.assertEqual(weights(np.array([[False, True, True, False]])).tolist(), [[2, 2, 0, 0]])

    def test_steps(self):
        """The step for a number of bits is found for weights of any size."""
        import torch

        from glimmer import coarse
        W = torch.randn(256, 512)
        for size in 1e-9, 1e-3, 1, 1e6:
            (got,), harm, step = coarse([(W * size, torch.ones(256, 1), torch.ones(512))], 2.3)
            p = torch.unique((got / step).round(), return_counts=True)[1] / W.numel()
            self.assertAlmostEqual(-(p * p.log2()).sum().item(), 2.3, delta=.02)
            self.assertAlmostEqual(harm / (got - W * size).double().square().sum().item(), .5, delta=1e-3)

    def test_all_steps(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            test_muse.original(folder)
            rng = np.random.default_rng(3)
            text, own = rng.integers(0, 544, (112, 96)), np.repeat(rng.random((112, 12)) < .6, 8, 1)  # it writes about half of the words itself
            np.savez(folder / 'texts.npz', train=text[:104], test=text[104:], names=['one'] * 4 + ['two'] * 4, own=own[:104], own_test=own[104:])
            run = lambda tool, *more: subprocess.run([sys.executable, tool, *map(str, more)], check=True, stdout=subprocess.PIPE, text=True,
                                                     env=os.environ | dict(ZERODRAM_LIBRARY=zd.core.library()._name)).stdout
            said, data = [], ('--data', folder / 'texts.npz', '--statistics', folder / 's.pt', '--length', 96)
            better = *data[:3], folder / 'better.pt', *data[4:]
            whole = ('run', *better, '--parts', folder / 'parts', '--few', 40, '--rows', 64, '--size', .0035, '--cache', 8, '--after', 1, 3)
            for more in (('statistics', *data, '--work', folder / 'states', '--few', 40, '--size', .0035, '--cache', 8),
                         ('measure', *data, '--out', folder / 'better.pt'), (*whole, '--stop', 2), whole,  # it goes on where it stopped
                         ('join', '--parts', folder / 'parts', '--out', folder / 'm.zdram', '--no-text', '--positions', 1024)):
                said.append(run(TOOL, more[0], folder, *more[1:]))
            self.assertEqual(len(re.findall('times what was expected', said[1])), 2 + 2 * len(re.findall('layer [0-9]+: heads', said[1])))
            self.assertIn('stopped before layer 2', said[2])
            self.assertIn('goes on with layer 2', said[3])
            self.assertAlmostEqual((folder / 'm.zdram').stat().st_size / .0035e9, 1, delta=.05)
            source, kl = muse.Original(muse.Weights(folder)), []
            with zd.Model(folder / 'm.zdram') as model:
                for ids, its, want in zip(text[104:], own[104:], source.run(list(text[104:]))):
                    with model.session(200) as s:
                        kl.append(gptoss.compare(source.scores(want), model.scores(zd.run([(s, ids)])[0]))[0][:-1][its[1:]].mean())
            expected = float(re.search(r'all others +KL ([0-9.]+)', said[3])[1])  # what the compressor says about the same texts
            print(f'KL {np.mean(kl):.4f}, expected {expected:.4f}')
            self.assertLess(expected, .3)
            self.assertLess(abs(np.mean(kl) / expected - 1), .2)
            self.guesses(folder, run, text[104:])

    def guesses(self, folder, run, texts):
        """The network's states in the engine are those of the original network, but for the rounding. All words of the real model have vectors of the same
        length, and the file of the network counts on that. Those of this small model get it here."""
        import torch
        from safetensors.torch import save_file

        import flash
        net = test_flash.Source(1, 128, after=[1, 3], vocab=544)
        (folder / 'net').mkdir()
        save_file({k: v.contiguous() for k, v in net.t.items()}, folder / 'net/model.safetensors')
        (folder / 'net/config.json').write_text(json.dumps(net.config))
        print(run(TOOL.with_name('flash.py'), folder / 'm.zdram', folder / 'net', folder / 'parts', folder / 'm.scout', folder, '--places', 400))
        net, x = flash.Net(net), np.load(folder / 'parts/after.npz')
        back, table, far = np.argsort(x['spot']), muse.Weights(folder)(muse.TOP + 'embed_tokens.weight'), []
        with zd.Model(folder / 'm.zdram') as model, torch.no_grad():
            model.flare(folder / 'm.scout')
            for i, text in enumerate(texts):
                after = 30 + 8 * i
                with model.session(200) as s:
                    states = s.append(text[:after], states=after)[1].reshape(after, 2, 128)[:, :, back]
                    last = table[text[after]]
                    h = torch.tensor(np.stack([last / np.sqrt((last * last).mean()) * x['first']] + [table[5]] * 7), dtype=torch.float)
                    known = net.text(torch.tensor(states).flatten(1).to(flash.dev))
                    want = net.run([known], [(0, after)], h[None].to(flash.dev))[0, 1:].cpu()
                    got = torch.tensor(s.ahead(text[after], 7)[:, back] / x['size'][back])
                far.append(((got - want).square().sum(1) / want.square().sum(1)).sqrt())
                print('text', i, 'far', *(f'{v:.3f}' for v in far[-1]))
        usual = torch.stack(far).median(0).values
        print('far', *(f'{v:.3f}' for v in usual))
        self.assertLess(usual.max(), .5)  # 1.4 if they had nothing to do with each other


if __name__ == '__main__':
    unittest.main()
