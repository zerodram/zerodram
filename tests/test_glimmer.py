"""The compressor for Muse Glimmer on an ordinary processor, with a small model of random weights. It needs torch, which the other tests do not need."""
import importlib.util
import os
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
            data = '--data', folder / 'texts.npz', '--statistics', folder / 's.pt', '--length', 96
            for more in (('statistics', *data, '--work', folder / 'states', '--few', 40, '--size', .0035, '--cache', 8),
                         ('run', *data, '--parts', folder / 'parts', '--few', 40, '--rows', 64, '--size', .0035, '--cache', 8),
                         ('join', '--parts', folder / 'parts', '--out', folder / 'm.zdram', '--no-text', '--positions', 1024)):
                subprocess.run([sys.executable, TOOL, more[0], folder, *map(str, more[1:])], check=True, env=os.environ | dict(ZERODRAM_LIBRARY=zd.core.library()._name))
            self.assertLess((folder / 'm.zdram').stat().st_size, 1.05 * .0035e9)
            source = muse.Original(muse.Weights(folder))
            want, = source.run([text[-1]])
            with zd.Model(folder / 'm.zdram') as model, model.session(200) as s:
                a, b = source.scores(want), model.scores(zd.run([(s, text[-1])])[0])
            far, (kl, same) = np.abs(a - b).max(1) / np.abs(a).max(1), gptoss.compare(a, b)
            print(f'far {np.median(far):.4f}, KL {kl.mean():.4f}, same {same.mean():.3f}')
            self.assertLess(np.median(far), .2)
            self.assertLess(kl.mean(), .2)


if __name__ == '__main__':
    unittest.main()
