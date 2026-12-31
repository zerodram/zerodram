"""The small file that guesses several words at once for a model of kind 'large' (src/flare.hpp)."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

import synthetic
import test_server
import zerodram as zd
from test_deep import text
from test_engine import VOCAB, largest_error, same, tokens
from test_program import PROGRAM, TEXT
from test_sieve import make

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'large'))
import flare  # noqa: E402

HD = flare.HD


class Net(flare.Net):
    """A network with random weights. size: how large what its layers add is."""

    def __init__(self, seed, dim, after=(0, 1), layers=2, heads=4, kv=2, hidden=96, size=1.):
        rng = np.random.default_rng(seed)
        noise = lambda *s: rng.normal(size=s).astype('f')
        near = lambda n: np.exp(.2 * noise(n))
        self.dim, self.layers, self.heads, self.kv, self.hidden = dim, layers, heads, kv, hidden
        self.after, self.mask, self.t, self.rounded = list(after), 5, {}, {}
        for l in range(layers):
            a, m, own = f'layers.{l}.self_attn.', f'layers.{l}.mlp.', kv * HD
            for name, k, n in ((a + 'k_proj_target', dim, own), (a + 'v_proj_target', dim, own), (a + 'q_proj', dim, heads * HD), (a + 'k_proj', dim, own),
                               (a + 'v_proj', dim, own), (a + 'o_proj', heads * HD, dim), (m + 'gate_proj', dim, hidden), (m + 'up_proj', dim, hidden),
                               (m + 'down_proj', hidden, dim)):
                last = size if name[-6:] in ('o_proj', 'n_proj') else 1
                self.t[name + '.weight'] = last * noise(n, k) / k**.5
                if name.startswith(a):
                    self.t[name + '.bias'] = .1 * last * noise(n)
            for name, n in ((a + 'q_norm', HD), (a + 'k_norm', HD), (f'layers.{l}.input_layernorm', dim), (f'layers.{l}.post_attention_layernorm', dim)):
                self.t[name + '.weight'] = near(n)
        self.t['hidden_norm.weight'], self.t['norm.weight'] = near(dim), near(dim)
        self.speed, self.swell = flare.speeds(150000., dict(factor=32., original_max_position_embeddings=4096, beta_fast=32., beta_slow=1.))
        mix = np.exp(noise(layers, len(self.after)))
        self.mix, self.empty = mix / mix.sum(1, keepdims=True), noise(dim)
        for l in range(layers):
            for names in self.names(l):
                self.rounded[names[0]] = flare.round_off(*self.weights(names))[0]


class Flare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def pair(self, name, seed=1, places=4, net={}, **shape):
        a, b = (Path(self.folder.name) / f'{name}.{x}' for x in ('zdram', 'scout'))
        m = synthetic.large(a, seed=seed, layers=3, calm=True, **shape)
        n = Net(seed, len(m['norm']), **net)
        flare.write(b, a, n, np.ones(n.dim, 'f'), places=places)
        return a, b, n

    def test_against_numpy(self):
        """Its states, for texts that are shorter and longer than what it knows of them."""
        for seed, (shape, net) in enumerate(((dict(), dict()), (dict(head=64, heads=6, kv=3), dict(layers=3, heads=8, kv=1, hidden=128, after=[1])))):
            a, b, n = self.pair(f'numpy{seed}', seed, places=6, net=net, **shape)
            ids = tokens(seed, 330)
            with zd.Model(a, 3) as m:
                m.flare(b)
                with m.session(400) as s:
                    states = []
                    for start, end in ((0, 3), (3, 41), (41, 290), (290, 329)):
                        x = s.append(ids[start:end], states=end - start)[1]
                        states.append(np.reshape(x, (end - start, len(n.after), -1)))
                        for count in 1, 3, 5:
                            h = np.tile(n.empty, (count + 1, 1))
                            h[0] = m.seen([ids[end]])[0]
                            want = n.run([np.concatenate(states)], [(0, end)], h)[1:]
                            got = s.ahead(ids[end], count)
                            self.assertEqual(got.shape, want.shape)
                            self.assertLess(largest_error(got, want).max(), .04)  # its inputs have 8 bits

    def test_histories(self):
        """What it knows of a conversation is what the conversation has now, however it came to that."""
        a, b, _ = self.pair('histories')
        ids, other = tokens(1, 200), tokens(2, 200)
        with zd.Model(a, 4) as m:
            m.flare(b)

            def fresh(x):
                with m.session(300) as s:
                    for i in x[:-1]:
                        s.append([i])
                    return s.ahead(x[-1])
            with m.session(300) as s, m.session(300) as late:
                s.append(ids[:90])
                self.assertTrue(same(s.ahead(ids[90]), fresh(ids[:91])))
                self.assertTrue(same(s.ahead(ids[90]), s.ahead(ids[90])))
                self.assertFalse(same(s.ahead(ids[90]), s.ahead(other[90])))
                with s.fork() as t:
                    t.append(other[:20])
                    s.append(ids[90:140])
                    self.assertTrue(same(t.ahead(7), fresh(np.r_[ids[:90], other[:20], 7])))
                self.assertTrue(same(s.ahead(7), fresh(np.r_[ids[:140], 7])))
                s.rewind(35)
                self.assertTrue(same(s.ahead(7), fresh(np.r_[ids[:35], 7])))
                zd.run([(s, other[:11]), (late, ids[:50])])  # several in one pass
                self.assertTrue(same(s.ahead(7), fresh(np.r_[ids[:35], other[:11], 7])))
                self.assertTrue(same(late.ahead(7), fresh(np.r_[ids[:50], 7])))
                s.tree(np.r_[other[11:14], ids[1:4]], [-1, 0, 1, 0, 3, 3])  # two ways, and one of them is kept
                s.keep([0, 3, 5])
                self.assertTrue(same(s.ahead(7), fresh(np.r_[ids[:35], other[:12], ids[[1, 3]], 7])))
                with self.assertRaises(zd.Error):
                    s.ahead(7, 4)
                with self.assertRaises(zd.Error):
                    s.ahead(VOCAB)

    def test_refused(self):
        a, b, _ = self.pair('one', 1)
        c, d, _ = self.pair('two', 2)
        with zd.Model(a) as m:
            for wrong in a, d, a.with_name('missing.scout'):
                with self.assertRaises(zd.Error):
                    m.flare(wrong)
            with m.session(20) as s:
                s.append([1, 2, 3])
                with self.assertRaises(zd.Error):  # nothing guesses for it
                    s.ahead(4)
            good = b.read_bytes()
            bad = b.with_name('bad.scout')
            for data in good[:-64], good + bytes(64), good[:300], *(good[:i] + bytes([good[i] ^ 1]) + good[i + 1:] for i in (9, 40, 100, 600, 5000, len(good) - 70)):
                bad.write_bytes(data)
                with self.assertRaises(zd.Error):
                    m.flare(bad)
            m.flare(b)
        self.assertNotEqual(good, d.read_bytes())

    def answer(self, model, question, *options):
        r = subprocess.run([PROGRAM, 'run', model, '--threads', '2', '--json', '--max-tokens', '90', '--context', '500', *options, question], capture_output=True, timeout=100)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(b'scout', r.stderr)
        return json.loads(r.stdout)

    def test_answers(self):
        """The same with it. One network knows nothing. The other one is right when no chance is involved: its model says one word again and
        again."""
        a, _, _ = self.pair('random', 3, text=text(3))
        c, d, n = self.pair('right', 4, net=dict(size=1e-4), text=text(4), after=np.arange(VOCAB))
        with zd.Model(c) as m, m.session(300) as s:
            state = s.append(m.chat([dict(role='user', content=TEXT[0])]))
            n.empty, n.t['norm.weight'] = state.astype('f'), np.ones(n.dim, 'f')
            flare.write(d, c, n, np.ones(n.dim, 'f'))
        for model in a, c:
            tried, right = [0, 0], [0, 0]
            for i, q in enumerate(TEXT[:4]):
                options = '--temperature', ('.8', '0')[i % 2], '--seed', str(i)
                want = self.answer(model, q, *options, '--no-scout')
                for limit in (), ('--threads', '5'), ('--memory', '1'):
                    with self.subTest(model=model.name, question=q, limit=limit):
                        got = self.answer(model, q, *options, *limit)
                        self.assertEqual(*([r[k] for k in ('text', 'state', 'tokens')] for r in (got, want)))
                        tried[i % 2] += got['drafted']
                        right[i % 2] += got['drafted_right']
            self.assertGreater(min(tried), 5)
        self.assertEqual(right[1], tried[1])

    def test_choice(self):
        """Its states are large in other places than those of the model, so the rough copy of the table (src/sieve.hpp) needs some of them, too. A copy
        that was made without them is not asked for its words."""
        a, b, _ = self.pair('choice', seed=4, places=6)
        c, d = (Path(self.folder.name) / f'choice{x}.sieve' for x in ('', 2))
        ids = tokens(4, 900)
        ahead = lambda path: int(np.fromfile(path, '<i4', offset=264, count=1)[0])
        with zd.Model(a, 2) as m:
            own, net = [], []
            m.flare(b)
            for start in 0, 300, 600:
                with m.session(400) as s:
                    for i in range(start, start + 290, 10):
                        own.append(zd.run([(s, ids[i:i + 10])])[0])
                        net.append(s.ahead(ids[i + 10], 5))
            own, net = np.concatenate(own), np.concatenate(net)
            choose = lambda m, k: [m.select(net[i:i + 15], 64, False, ahead=k) for i in range(0, 435, 15)]
            want = choose(m, True)
        with zd.Model(a, 2) as m:  # without the network
            make(c, a, m, own[:400], 28, 14, most=(100, 64))
            m.flare(b)
            m.sieve(c)
            self.assertEqual(ahead(c), 0)
            right = [[same(x[0], y[0]) and same(x[1], y[1]) for x, y in zip(choose(m, k), want)] for k in (True, False)]
            self.assertTrue(all(right[0]))
            self.assertFalse(all(right[1]))  # what the copy says of them. It is a very small one
        for before in False, True:  # the engine makes its own one, also in the place of one that does not know such states
            if not before:
                d.unlink(missing_ok=True)
            else:
                shutil.copy(c, d)
            with self.subTest(before=before), zd.Model(a, 2) as m:
                m.flare(b)
                m.study(d)
                self.assertFalse(m.stats()['quick'])
                end, i = time.time() + 20, 0
                while not m.stats()['quick'] and time.time() < end:
                    m.select(own[i % 800:i % 800 + 7], 40, False)
                    m.select(net[i % 400:i % 400 + 5], 40, False, ahead=True)
                    i += 7
                self.assertEqual((m.stats()['quick'], ahead(d)), (1, 1))
                found = [np.isin(p, q).mean() for x, y in zip(want, choose(m, True)) for p, q in zip(x[0], y[0])]
                self.assertGreater(np.mean(found), .98)
            with zd.Model(a, 2) as m:  # the next time it is there
                m.flare(b)
                m.study(d)
                self.assertTrue(m.stats()['quick'])

    def test_little_memory(self):
        """It is left out if many experts have to come from the disk, since every guess needs others."""
        a, b, _ = self.pair('little', 6, text=text(6))
        Server, size = test_server.Server, a.stat().st_size / 1e6
        Server.model = str(a)
        for memory, wanted in (None, True), (size + 100, True), (1, False):
            with self.subTest(memory=memory):
                process = Server.start(*[] if memory is None else ['--memory', str(memory)])
                try:
                    self.assertEqual(Server.json(None, '/engine', 'GET')['settings']['scout'], wanted)
                finally:
                    process.terminate()
                    self.assertNotIn(b'scout', process.communicate(timeout=20)[1])

    def test_damaged(self):
        """The model answers without it, and says why."""
        a, b, _ = self.pair('damaged', 5, text=text(5))
        want = self.answer(a, TEXT[0], '--no-scout', '--temperature', '0')
        data = bytearray(b.read_bytes())
        data[5000] ^= 1
        b.write_bytes(data)
        r = subprocess.run([PROGRAM, 'run', a, '--json', '--threads', '2', '--max-tokens', '90', '--context', '500', '--temperature', '0', TEXT[0]], capture_output=True, timeout=100)
        self.assertEqual(r.returncode, 0)
        self.assertIn(b'damaged', r.stderr)
        self.assertEqual(json.loads(r.stdout)['text'], want['text'])


if __name__ == '__main__':
    unittest.main()
