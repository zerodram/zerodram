"""Long texts with a neural engine. On most computers a library with plain loops takes its place, see neural.cpp."""
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import hybrids
import synthetic
import test_server
import zerodram as zd
from test_deep import text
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
    near=dict(ways=synthetic.RAW, window=40),
    common=dict(experts=64, top=8, kv=2, heads=4, dim=256, ways=synthetic.RAW | synthetic.GATED | synthetic.SIGMOIDS, muse=dict(scale=3.66)),
    closed=dict(experts=0, heads=16, hidden=256, layers=4, ways=synthetic.GATED | synthetic.CLOSED, window=300, muse=dict(least=1e-8, cap=20., free=4)),
    vast=dict(experts=0, dim=64, heads=2, kv=1, hidden=19968, two=False, ways=synthetic.GATED | synthetic.CLOSED, window=300, muse=dict(least=1e-8, cap=20., free=4)))
DEEP = dict(
    older=dict(choice=100),
    first=dict(dim=192, hidden=96, heads=16, query=96, rank=64, experts=64, ratios=(4, 128, 0), hashed=1, choice=700))

# What a process of its own prints: rows that the engine has helped with. It leaves the states of the last tokens in a file.
READ = '''
import os, sys, numpy as np, zerodram as zd
ids = np.load(sys.argv[2]).tolist()
with zd.Model(sys.argv[1], 3, int(sys.argv[4]), int(sys.argv[5])) as m, m.session(len(ids)) as s:
    for name in sys.argv[6:]:
        v = np.load(name)
        m.picture(v.reshape(-1, v.shape[-1]), *v.shape[:2])
    first, last = ids[:-8], ids[-8:]
    out = [s.append(first)] + [s.append([i]) for i in last]
    s.rewind(len(first) - 30)  # another end, from a state that it has kept: the processor does it
    out.append(s.append(ids[len(first) - 30:]))
    np.save(sys.argv[3], np.array(out))
    print(m.stats()['neural'])
'''


class Exact(synthetic.DeepReference):
    def product(self, x, w):
        weights, _, scale, bias = w
        return (x @ weights.astype('d')) * scale + bias


@unittest.skipUnless(platform.machine() in ('arm64', 'aarch64'), 'it needs a processor like that of a Mac')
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
        for i, (name, shape) in enumerate(DEEP.items()):
            synthetic.deep(cls.path / f'{name}.zdram', 80 + i, share=.2, calm=True, positions=4096, **shape)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def read(self, name, ids, flags=NEURAL, memory=0, library=None, pictures=(), **more):
        """The states, and how many rows the engine has helped with."""
        np.save(self.path / 'ids.npy', ids)
        env = dict(os.environ, **more)
        env.pop('ZERODRAM_NEURAL', None)
        if library:
            env['ZERODRAM_NEURAL'] = str(library)
        r = subprocess.run([sys.executable, self.path / 'read.py', self.path / f'{name}.zdram', self.path / 'ids.npy', self.path / 'out.npy',
                            str(flags), str(memory), *pictures], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return np.load(self.path / 'out.npy'), int(r.stdout)

    def test_close(self):
        """The states are nearly those of the processor, whose inputs have eight bits. Where the models choose older tokens this
        makes a difference, see test_exact."""
        for name in (*HYBRIDS, *LARGE, *DEEP):
            ids = tokens(5, LONG + 8)
            want, none = self.read(name, ids, 0, library=self.loops)
            self.assertEqual(none, 0)
            for memory in 0, 1 << 30:
                with self.subTest(name=name, memory=memory):
                    got, rows = self.read(name, ids, memory=memory, library=self.loops)
                    self.assertEqual(rows, LONG)
                    self.assertLess(np.median(largest_error(got, want)), .2 if name in DEEP else .1)
                    again, _ = self.read(name, ids, memory=memory, library=self.loops)
                    self.assertTrue(np.array_equal(got, again))

    def test_pictures(self):
        """Pictures among the tokens, as many as in a text with figures."""
        for name in 'mixed', 'wide':
            shapes, ids, files = ((30, 34), (9, 7), (16, 16)), [], []
            with zd.Model(self.path / f'{name}.zdram') as m:
                rng = np.random.default_rng(3)
                for i, (rows, columns) in enumerate(shapes):
                    v = 3 * rng.normal(size=(rows, columns, m.dim)).astype('f')
                    files.append(self.path / f'picture{i}.npy')
                    np.save(files[-1], v)
                    ids += [*tokens(i, 300), *m.picture(v.reshape(-1, m.dim), rows, columns).ids]
            ids = np.array([*ids, *tokens(9, LONG + 8 - len(ids))])
            want, _ = self.read(name, ids, 0, library=self.loops, pictures=files)
            got, rows = self.read(name, ids, library=self.loops, pictures=files)
            self.assertEqual(rows, LONG)
            self.assertLess(np.median(largest_error(got, want)), .1)

    def test_short(self):
        """Texts of a page or two. The processor computes the experts that few of their tokens need, and reads still shorter texts alone."""
        for name in HYBRIDS:
            for n in 600, 710, 1024, 1100, 2047:
                ids = tokens(5, n + 8)
                want, _ = self.read(name, ids, 0, library=self.loops)
                for memory in 0, 1 << 30:
                    with self.subTest(name=name, n=n, memory=memory):
                        got, rows = self.read(name, ids, memory=memory, library=self.loops)
                        self.assertEqual(rows >= n, n > 600)
                        if not rows:
                            self.assertTrue(np.array_equal(got, want))
                            continue
                        self.assertLess(np.median(largest_error(got, want)), .1)
                        again, _ = self.read(name, ids, memory=memory, library=self.loops)
                        self.assertTrue(np.array_equal(got, again))

    def test_changes(self):
        """A model that is another one with thin changes, see src/thin.hpp. Here they are a part of the weights."""
        ids = tokens(5, LONG + 8)
        for name, rank in ('mixed', 32), ('wide', 64), ('broad', 32):
            m = hybrids.hybrid(self.path / 'other.zdram', 66, share=.2, calm=True, positions=4096, **HYBRIDS[name])
            hybrids.changes(self.path / 'changed.zdram', self.path / 'other.zdram', m, rank=rank)
            want, _ = self.read('changed', ids, 0, library=self.loops)
            other, _ = self.read('other', ids, 0, library=self.loops)
            self.assertGreater(np.median(largest_error(want, other)), .2)
            for memory in 0, 1 << 30:
                with self.subTest(name=name, memory=memory):
                    got, rows = self.read('changed', ids, memory=memory, library=self.loops)
                    self.assertEqual(rows, LONG)
                    self.assertLess(np.median(largest_error(got, want)), .1)

    def test_exact(self):
        """The engine is closer to numbers without any rounding than the processor is."""
        lengths = range(2048, 2150, 20)
        ids = tokens(5, lengths[-1])
        model = synthetic.deep(self.path / 'exact.zdram', 80, share=.2, calm=True, positions=4096, ratios=(4, 128), choice=400)
        want, far = Exact(model, 4096).run(ids), {0: [], NEURAL: []}
        for n in lengths:
            for flags, all in far.items():
                got, rows = self.read('exact', np.append(ids[:n], [1] * 8), flags, library=self.loops)
                self.assertEqual(rows, n if flags else 0)
                all.append(float(largest_error(got[:1], want[n - 1:n])[0]))
        self.assertLess(np.median(far[NEURAL]), min(.03, .5 * np.median(far[0])), far)

    def test_parts(self):
        """If the memory limit has no room for a whole text, it goes through the layers in parts, each of them after the tokens before it."""
        many = 12000
        ids = tokens(5, many + 8)
        for make, shape, first in ((hybrids.hybrid, HYBRIDS['mixed'], 234), (synthetic.large, LARGE['experts'], 229), (synthetic.deep, DEEP['older'], 344)):
            with self.subTest(kind=make.__name__):
                make(self.path / 'parts.zdram', 60, calm=True, positions=1 << 14, **shape)
                with zd.Model(self.path / 'parts.zdram', 1, 0, 1) as m:
                    least = m.stats()['least']
                want, rows = self.read('parts', ids, library=self.loops)
                self.assertEqual(rows, many)
                for more in range(first, first + 60, 5):  # megabytes: first too few, then parts, then all of it
                    got, rows = self.read('parts', ids, memory=least + (more << 20), library=self.loops)
                    if rows == many:
                        break
                self.assertEqual(rows, many)
                self.assertLess(np.median(largest_error(got, want)), .1)
                self.assertFalse(np.array_equal(got, want))  # the experts of a part have other rows next to each other

    def test_failure(self):
        """If the engine fails, the processor begins again, and the results have the same bits as without it."""
        ids = tokens(6, LONG + 8)
        for name in 'mixed', 'older':
            want, _ = self.read(name, ids, 0, library=self.loops)
            for after in 0, 1, 40, 70:
                with self.subTest(name=name, after=after):
                    got, rows = self.read(name, ids, library=self.loops, NEURAL_FAILS=str(after))
                    self.assertEqual(rows, 0)
                    self.assertTrue(np.array_equal(got, want))

    def test_late(self):
        """An engine that is not ready yet: the processor reads this text, and the engine one that comes some seconds later."""
        ids = tokens(6, LONG)
        (self.path / 'late.py').write_text('''
import sys, time, numpy as np, zerodram as zd
ids = np.load(sys.argv[2]).tolist()
with zd.Model(sys.argv[1], 3, int(sys.argv[4])) as m:
    out = []
    for pause in 0, 0, 6.5:
        time.sleep(pause)
        with m.session(len(ids)) as s: out.append(s.append(ids))
        print(m.stats()['neural'])
    np.save(sys.argv[3], np.array(out))
''')
        np.save(self.path / 'ids.npy', ids)
        got = []
        for flags in 0, NEURAL:
            r = subprocess.run([sys.executable, self.path / 'late.py', self.path / 'mixed.zdram', self.path / 'ids.npy', self.path / 'out.npy', str(flags)],
                               env=dict(os.environ, ZERODRAM_NEURAL=str(self.loops), NEURAL_LATE='30'), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            got.append((np.load(self.path / 'out.npy'), [int(n) for n in r.stdout.split()]))
        (want, none), (out, rows) = got
        self.assertEqual((none, rows), ([0] * 3, [0, 0, LONG]))
        self.assertTrue(np.array_equal(out[:2], want[:2]))
        self.assertFalse(np.array_equal(out[2], want[2]))

    def test_several_at_once(self):
        """Long texts that come at the same time are read one after the other, each of them as a whole."""
        hybrids.hybrid(self.path / 'spoken.zdram', seed=6, positions=4096, text=text(6))

        class Server(test_server.Server):
            model = str(self.path / 'spoken.zdram')
        ask = [f'{i} ' + 'Tell me more. ' * 250 for i in range(3)]
        run = lambda prompt: Server.json(dict(prompt=prompt, max_tokens=1, temperature=0), '/v1/completions')
        out = []
        for at_once in False, True:
            process = Server.start('--sessions', '4', env=dict(ZERODRAM_NEURAL=str(self.loops)))
            try:
                with ThreadPoolExecutor(3 if at_once else 1) as pool:
                    got = list(pool.map(run, ask))
            finally:
                process.terminate()
                process.communicate(timeout=20)
            out.append([(g['choices'][0]['text'], g['usage']['prompt_tokens'], g['zerodram']['passes']) for g in got])
        self.assertEqual(out[0], out[1])
        for _, n, passes in out[1]:
            self.assertGreater(n, 2048)
            self.assertLess(passes, 3)

    @unittest.skipUnless(sys.platform == 'darwin', 'only a Mac has one')
    def test_real_one(self):
        """The same with the neural engine of this computer. Without one the processor does it."""
        ids = tokens(5, LONG + 8)
        for name in (*HYBRIDS, *LARGE, *DEEP):
            with self.subTest(name=name):
                want, _ = self.read(name, ids, library=self.loops)
                got, rows = self.read(name, ids)
                if not rows:
                    self.skipTest('there is none')
                self.assertLess(np.median(largest_error(got, want)), .1)


if __name__ == '__main__':
    unittest.main()
