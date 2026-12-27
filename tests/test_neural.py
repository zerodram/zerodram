"""Long texts with a neural engine. On most computers a library with plain loops takes its place, see neural.cpp."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import hybrids
import synthetic
from test_engine import largest_error, tokens

ROOT = Path(__file__).resolve().parents[1]
LONG, NEURAL = 2600, 64
HYBRIDS = dict(
    mixed=dict(looks=(0, 1, 0, 1), dim=128, hidden=64),
    wide=dict(looks=(1, 0, 0), dim=256, hidden=128, heads=4, kv=2, head=64, experts=64),
    plain=dict(looks=(0, 0, 1), dim=192, hidden=96, twins=3),
    broad=dict(looks=(0, 1, 0), dim=128, hidden=64, keys=16))  # one of its tables has 12352 columns, like the one of Qwen4
FORMS = synthetic.RAW | synthetic.BOUNDED | synthetic.FOURS | synthetic.SINKS
LARGE = dict(
    dense=dict(experts=0, kv=2, heads=4, hidden=256),
    experts=dict(experts=64, top=8, kv=2, heads=4, dim=256, two=False),
    small=dict(head=64, heads=6, kv=3, experts=96, top=2, share=.35),
    numbers=dict(head=64, heads=8, ways=FORMS, layers=4),
    near=dict(ways=synthetic.RAW, window=40))

# What a process of its own prints: rows that the engine has helped with. It leaves the states of the last tokens in a file.
READ = '''
import os, sys, numpy as np, zerodram as zd
ids = np.load(sys.argv[2]).tolist()
with zd.Model(sys.argv[1], 3, int(sys.argv[4]), int(sys.argv[5])) as m, m.session(len(ids)) as s:
    first, last = ids[:-8], ids[-8:]
    out = [s.append(first)] + [s.append([i]) for i in last]
    s.rewind(len(first) - 30)  # another end, from a state that it has kept: the processor does it
    out.append(s.append(ids[len(first) - 30:]))
    np.save(sys.argv[3], np.array(out))
    print(m.stats()['neural'])
'''


class Neural(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.path = Path(cls.folder.name)
        cls.loops = cls.path / 'neural.so'
        subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++20', '-O2', '-shared', '-fPIC', ROOT / 'tests/neural.cpp', '-o', cls.loops], check=True)
        (cls.path / 'read.py').write_text(READ)
        for i, (name, shape) in enumerate(HYBRIDS.items()):
            hybrids.hybrid(cls.path / f'{name}.zdram', 60 + i, share=.2, calm=True, positions=4096, **shape)
        for i, (name, shape) in enumerate(LARGE.items()):
            synthetic.large(cls.path / f'{name}.zdram', 70 + i, calm=True, positions=4096, **shape)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def read(self, name, ids, flags=NEURAL, memory=0, library=None, **more):
        """The states, and how many rows the engine has helped with."""
        np.save(self.path / 'ids.npy', ids)
        env = dict(os.environ, **more)
        env.pop('ZERODRAM_NEURAL', None)
        if library:
            env['ZERODRAM_NEURAL'] = str(library)
        r = subprocess.run([sys.executable, self.path / 'read.py', self.path / f'{name}.zdram', self.path / 'ids.npy', self.path / 'out.npy',
                            str(flags), str(memory)], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return np.load(self.path / 'out.npy'), int(r.stdout)

    def test_close(self):
        """The states are nearly those of the processor, whose inputs have eight bits."""
        for name in (*HYBRIDS, *LARGE):
            ids = tokens(5, LONG + 8)
            want, none = self.read(name, ids, 0, library=self.loops)
            self.assertEqual(none, 0)
            for memory in 0, 1 << 30:
                with self.subTest(name=name, memory=memory):
                    got, rows = self.read(name, ids, memory=memory, library=self.loops)
                    self.assertEqual(rows, LONG)
                    self.assertLess(np.median(largest_error(got, want)), .1)
                    again, _ = self.read(name, ids, memory=memory, library=self.loops)
                    self.assertTrue(np.array_equal(got, again))

    def test_failure(self):
        """If the engine fails, the processor begins again, and the results have the same bits as without it."""
        ids = tokens(6, LONG + 8)
        want, _ = self.read('mixed', ids, 0, library=self.loops)
        for after in 0, 1, 40, 70:
            with self.subTest(after=after):
                got, rows = self.read('mixed', ids, library=self.loops, NEURAL_FAILS=str(after))
                self.assertEqual(rows, 0)
                self.assertTrue(np.array_equal(got, want))

    @unittest.skipUnless(sys.platform == 'darwin', 'only a Mac has one')
    def test_real_one(self):
        """The same with the neural engine of this computer. Without one the processor does it."""
        ids = tokens(5, LONG + 8)
        for name in (*HYBRIDS, *LARGE):
            with self.subTest(name=name):
                want, _ = self.read(name, ids, library=self.loops)
                got, rows = self.read(name, ids)
                if not rows:
                    self.skipTest('there is none')
                self.assertLess(np.median(largest_error(got, want)), .1)


if __name__ == '__main__':
    unittest.main()
