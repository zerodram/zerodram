"""The compressor for Muse Glimmer on an ordinary processor, with a small model of random weights. It needs torch, which the other tests do not need."""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import test_muse
import zerodram as zd
from test_muse import gptoss, muse

TOOL = Path(muse.__file__).with_name('glimmer.py')


@unittest.skipUnless(importlib.util.find_spec('torch') and importlib.util.find_spec('safetensors'), 'needs torch and safetensors')
class Compressor(unittest.TestCase):
    def test_all_steps(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            test_muse.original(folder)
            text = np.random.default_rng(3).integers(0, 544, (112, 96))
            np.savez(folder / 'texts.npz', train=text[:104], test=text[104:], names=['one'] * 4 + ['two'] * 4)
            said, data = [], ('--data', folder / 'texts.npz', '--statistics', folder / 's.pt', '--length', 96)
            for more in (('statistics', *data, '--work', folder / 'states', '--few', 40, '--size', .0035, '--cache', 8),
                         ('run', *data, '--parts', folder / 'parts', '--few', 40, '--rows', 64, '--size', .0035, '--cache', 8),
                         ('join', '--parts', folder / 'parts', '--out', folder / 'm.zdram', '--no-text', '--positions', 1024)):
                said.append(subprocess.run([sys.executable, TOOL, more[0], folder, *map(str, more[1:])], check=True, stdout=subprocess.PIPE, text=True,
                                           env=os.environ | dict(ZERODRAM_LIBRARY=zd.core.library()._name)).stdout)
            self.assertAlmostEqual((folder / 'm.zdram').stat().st_size / .0035e9, 1, delta=.05)
            source, kl = muse.Original(muse.Weights(folder)), []
            with zd.Model(folder / 'm.zdram') as model:
                for ids, want in zip(text[104:], source.run(list(text[104:]))):
                    with model.session(200) as s:
                        kl.append(gptoss.compare(source.scores(want), model.scores(zd.run([(s, ids)])[0]))[0][:-1].mean())
            expected = float(re.search(r'all others +KL ([0-9.]+)', said[1])[1])  # what the compressor says about the same texts
            print(f'KL {np.mean(kl):.4f}, expected {expected:.4f}')
            self.assertLess(expected, .3)
            self.assertLess(abs(np.mean(kl) / expected - 1), .2)


if __name__ == '__main__':
    unittest.main()
