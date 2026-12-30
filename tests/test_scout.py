"""Small files that guess for a hybrid model: scouts."""
import hashlib
import http.server
import json
import os
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import eyes
import hybrids
import synthetic
import test_library
import test_server
import test_sieve
import zerodram as zd
from test_deep import text
from test_engine import WAYS, largest_error, opened, same, tokens
from test_program import PROGRAM, TEXT


class Scout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def pair(self, name, idle=False, small={}, **shape):
        """A model and its scout: both files, and what they hold."""
        a, b = (Path(self.folder.name) / f'{name}.{x}' for x in ('zdram', 'scout'))
        m = hybrids.hybrid(a, idle=idle, **shape)
        return a, m, b, hybrids.scout(b, a, m, idle=idle, **small)

    def test_against_numpy(self):
        """What it starts from, its results, and those that come from its own state."""
        for seed, (shape, small) in enumerate(((dict(), {}), (dict(heads=4, kv=2, head=64, dim=160, experts=64), dict(experts=32, top=5, reach=20)),
                                               (dict(looks=(1, 0), place=0), dict(share=.3, vocab=1024)))):
            a, m, b, s = self.pair(f'numpy{seed}', small=dict(calm=True) | small, seed=seed, share=.2, calm=True, **shape)
            ids, most = tokens(seed, 141), 2e-2
            guide = hybrids.HybridReference(m)
            guide.run(ids[:-1])
            reference = hybrids.ScoutReference(s, guide, guide.states)
            for flags in 0, zd.SCALAR:
                with self.subTest(seed=seed, flags=flags), zd.Model(a, 2, flags) as big, big.scout(b, flags) as scout:
                    with big.session(200) as x, scout.session(200) as y:
                        (_, states), = zd.run([(x, ids[:-1])], True)
                        error = largest_error(states, np.reshape(guide.states, (len(states), -1)))
                        self.assertLess(np.median(error), most)
                        want = reference.run(np.append(ids[1:], [7, 9]))
                        h = zd.run([(y, ids[1:])], [states])[0][0]
                        error = largest_error(h, want[:-2])
                        self.assertLess(np.median(error), most)
                        state, last = states[-1:], []
                        y.rewind(len(ids) - 2)
                        for token in ids[-1], 7, 9:  # it goes on from its own state
                            (h1, state), = zd.run([(y, [token])], [state])
                            last.append(h1[0])
                        self.assertTrue(same(last[0], h[-1]))
                        self.assertLess(largest_error(np.array(last), want[-3:]).max(), 5 * most)
                        best, _ = scout.select(h, 3)
                        words = s['scout']['words']
                        self.assertTrue(np.isin(best, words).all())
                        self.assertTrue((best == words[np.argsort(-scout.scores(h), 1, 'stable')[:, :3]]).all())

    def test_same_bits(self):
        """The states of the model and the guesses are the same in every way to come to them, also when guesses are taken back."""
        a, m, b, s = self.pair('bits', seed=4, heads=4, kv=2, head=64)
        ids, wrong = tokens(4, 301), tokens(5, 400)
        with zd.Model(a, 3) as big, big.scout(b) as scout, big.session(400) as x, scout.session(400) as y:
            parts = [zd.run([(x, ids[i:i + 100])], True)[0] for i in range(0, 300, 100)]
            h, states = (np.concatenate(p) for p in zip(*parts))
            parts = [zd.run([(y, ids[1 + i:101 + i])], [states[i:i + 100]])[0] for i in range(0, 300, 100)]
            want, own = (np.concatenate(p) for p in zip(*parts))
            chosen = scout.select(want[:40], 5)
        for number, way in enumerate(WAYS):
            rng = np.random.default_rng(number)
            with self.subTest(way=way), opened(a, *way) as big, big.scout(b, way[0] & ~zd.DISK) as scout:
                with big.session(400) as x, big.session(400) as z, scout.session(400) as y, scout.session(400) as w:
                    n = 0
                    while n < 300:  # the model takes guesses back as well
                        k = min(300 - n, int(rng.choice([1, 1, 2, 5, 33, 150])))
                        more = int(rng.integers(0, 6))
                        got, state = zd.run([(x, np.append(ids[n:n + k], wrong[:more]))], True)[0]
                        n += k
                        x.rewind(n)
                        self.assertTrue(same(got[:k], h[n - k:n]) and same(state[:k], states[n - k:n]))
                    for k in 1, 40, 300:
                        z.rewind(0)
                        got, state = z.append(ids[:300], states=k)
                        self.assertTrue(same(got, h[299]) and same(state, states[300 - k:300]))
                    n = 0
                    while n < 300:
                        k = min(300 - n, int(rng.choice([1, 1, 2, 5, 33, 100])))
                        jobs = [(y, ids[1 + n:1 + n + k])] + ([(w, ids[1:1 + min(k, 40)])] if n else [])
                        out = zd.run(jobs, [states[n:n + k], states[:min(k, 40)]][:len(jobs)])
                        self.assertTrue(same(out[0][0], want[n:n + k]) and same(out[0][1], own[n:n + k]))
                        if n:
                            self.assertTrue(same(out[1][0], want[:min(k, 40)]))
                            w.rewind(0)
                        n += k
                        state = out[0][1][-1:]
                        for i in range(int(rng.integers(0, 6))):  # it goes on from its own state, and forgets this again
                            (_, state), = zd.run([(y, wrong[i:i + 1])], [state])
                        y.rewind(n)
                    got = scout.select(want[:40], 5)
                    self.assertTrue(same(got[0], chosen[0]) and same(got[1], chosen[1]))

    def test_refused(self):
        a, m, b, s = self.pair('one', seed=6)
        c, _, d, _ = self.pair('two', seed=7, dim=160)
        with self.assertRaisesRegex(zd.Error, 'only guesses for another model'):
            zd.Model(b)
        with zd.Model(a) as big:
            for wrong in a, d:
                with self.assertRaises(zd.Error):
                    big.scout(wrong)
            scout = big.scout(b)
        ids = tokens(1, 60)
        with scout, scout.session(100) as y:  # the model stays open for it
            states = np.random.default_rng(0).normal(size=(60, 512)).astype('f')
            with self.assertRaises(zd.Error):
                y.append(ids)
            with self.assertRaises(zd.Error):
                zd.run([(y, ids)])
            (h, _), = zd.run([(y, ids)], [states])
            y.rewind(30)
            with self.assertRaisesRegex(zd.Error, 'so far'):
                zd.run([(y, ids[30:])], [states[30:]])
            y.rewind(0)
            self.assertTrue(same(zd.run([(y, ids)], [states])[0][0], h))

    def answer(self, model, question, *options):
        r = subprocess.run([PROGRAM, 'run', model, '--threads', '2', '--json', '--max-tokens', '80', '--context', '400', *options, question],
                           capture_output=True, timeout=100)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(b'scout', r.stderr)
        return json.loads(r.stdout)

    def test_program(self):
        """The answers are the same with it. If all that counts is the last token it knows as much as the model, up to what is not
        among its tokens: without chance it is right, and with it the server also tries what is worth its time only now and then."""
        for idle in False, True:
            more = dict(small=dict(vocab=1024), grams=0) if idle else {}
            a, _, _, _ = self.pair(f'program{idle}', idle=idle, seed=6, calm=True, text=text(6), **more)
            tried, right = [0, 0], [0, 0]
            for i, q in enumerate(TEXT):
                options = '--temperature', ('.8', '0')[i % 2], '--seed', str(i), '--top-k', '10'  # it looks at 16 tokens
                want = self.answer(a, q, *options, '--no-scout')
                self.assertEqual(want['drafted'], 0)
                for limit in ((), ('--memory', '1'), ('--threads', '5')):
                    with self.subTest(idle=idle, question=q, limit=limit):
                        got = self.answer(a, q, *options, *limit)
                        self.assertEqual(*([r[k] for k in ('text', 'state', 'tokens')] for r in (got, want)))
                        tried[i % 2] += got['drafted']
                        right[i % 2] += got['drafted_right']
            self.assertGreater(min(tried), 5)
            if idle:
                self.assertGreater(right[0], tried[0] * .5)
                self.assertGreater(right[1], tried[1] * .95)

    def test_damaged(self):
        """The model answers without it, and says why."""
        a, _, b, _ = self.pair('damaged', seed=6, text=text(6))
        want = self.answer(a, TEXT[0], '--no-scout', '--temperature', '0')
        data = bytearray(b.read_bytes())
        data[5000] ^= 1
        b.write_bytes(data)
        r = subprocess.run([PROGRAM, 'run', a, '--json', '--max-tokens', '80', '--context', '400', '--temperature', '0', TEXT[0]],
                           capture_output=True, timeout=100)
        self.assertEqual(r.returncode, 0)
        self.assertIn(b'damaged', r.stderr)
        self.assertEqual(json.loads(r.stdout)['text'], want['text'])

    def test_library(self):
        """It comes with its model, and leaves with it. So do the file with which the model sees, and the one that finds likely words."""
        a, _, b, _ = self.pair('library', seed=6, calm=True, text=text(6))
        folder = Path(self.folder.name)
        eyes.eye(folder / 'c', a)
        with zd.Model(a, 2) as m:
            test_sieve.make(folder / 'd', a, m, test_sieve.states(m, 1, 200))
        Shelf.files, Shelf.asked = dict(a=a.read_bytes(), b=b.read_bytes(), c=(folder / 'c').read_bytes(), d=(folder / 'd').read_bytes()), []
        shelf = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Shelf)
        threading.Thread(target=shelf.serve_forever, daemon=True).start()
        self.addCleanup(shelf.server_close)
        self.addCleanup(shelf.shutdown)
        file = lambda k: dict(url=f'http://127.0.0.1:{shelf.server_port}/{k}', bytes=len(Shelf.files[k]),
                              sha256=hashlib.sha256(Shelf.files[k]).hexdigest())
        entry, env, models = dict(id='m', file='m.zdram', name='M', **file('a')), {}, folder / 'models'
        other = dict(url=f'http://localhost:{shelf.server_port}/b')  # it may come from another place
        here = lambda: {p.name: p.read_bytes() for p in models.iterdir() if p.suffix in ('.zdram', '.scout', '.sieve', '.eyes')}
        whole = {'m.zdram': Shelf.files['a'], 'm.scout': Shelf.files['b'], 'm.sieve': Shelf.files['d'], 'm.eyes': Shelf.files['c']}

        def program(*words, **scout):
            (folder / 'list.json').write_text(json.dumps(dict(models=[dict(entry, scout=file('b') | other | scout, sieve=file('d'), eyes=file('c'))])))
            env.update(os.environ, ZERODRAM_MODELS=str(folder / 'list.json'), ZERODRAM_FOLDER=str(models))
            return subprocess.run([PROGRAM, *words], capture_output=True, text=True, env=env, timeout=60)

        def again(i):  # each into a folder of its own
            return subprocess.run([PROGRAM, 'get', 'm'], capture_output=True, text=True, env=dict(env, ZERODRAM_FOLDER=str(folder / f'try{i}')), timeout=60)

        r = program('get', 'm', sha256='0' * 64)  # the model works without it
        self.assertEqual((r.returncode, Path(r.stdout.strip())), (0, models / 'm.zdram'), r.stderr)
        self.assertIn('has not arrived', r.stderr)
        self.assertEqual(here(), {k: v for k, v in whole.items() if k != 'm.scout'})
        with ThreadPoolExecutor(6) as crew:  # what is damaged comes again. One in eight waited for ever
            self.assertEqual({r.returncode for r in crew.map(again, range(18))}, {0})
        Shelf.asked.clear()
        self.assertEqual(program('get', 'm').returncode, 0)
        self.assertEqual(here(), whole)
        self.assertEqual({way for way, _ in Shelf.asked}, {'b'})
        r = json.loads(program('run', 'm', '--json', '--max-tokens', '60', '--temperature', '0', TEXT[0]).stdout)
        self.assertGreater(r['drafted'], 0)
        for wrong in dict(url='http://example.org/b'), dict(sha256='0'), dict(bytes=0):
            self.assertIn('damaged', program('get', **wrong).stderr)
        program('get')
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            Shop.port = s.getsockname()[1]
        p = subprocess.Popen([PROGRAM, 'serve', '--port', str(Shop.port), '--threads', '2'], env=env, stderr=subprocess.PIPE)
        try:
            for _ in range(200):
                try:
                    socket.create_connection(('127.0.0.1', Shop.port), 1).close()
                    break
                except OSError:
                    time.sleep(.05)
            state = lambda j: [x['state'] for m in j['models'] for x in (m, m['scout'], m['sieve'], m['eyes'])]
            self.assertEqual(state(Shop.get('/library')), ['here'] * 4)
            Shop.json(dict(model='m.zdram'), '/engine')
            for _ in range(200):
                if (now := Shop.get('/engine'))['model']:
                    break
                time.sleep(.05)
            self.assertTrue(all(now['settings'][k] for k in ('scout', 'sieve', 'eyes')))
            self.assertEqual(state(Shop.json(dict(remove='m.zdram'), '/library')), ['none'] * 4)
            self.assertEqual(here(), {})
        finally:
            p.terminate()
            p.communicate(timeout=20)


class Shelf(test_library.Shelf):
    """Sends several files."""
    files = {}

    def do_GET(self):
        self.content = self.files[self.path.strip('/')]
        super().do_GET()


class Shop:
    call, json, get = (classmethod(getattr(test_server.Server, k).__func__) for k in ('call', 'json', 'get'))


class Scouted(test_server.Server):
    """All tests of the server with a scout."""
    test_only_read = test_open_message = None  # models of this kind cannot go back to every token of a text

    @classmethod
    def setUpClass(cls):
        cls.old, os.environ['ZERODRAM_MODEL'] = os.environ.get('ZERODRAM_MODEL'), ''
        cls.place = tempfile.TemporaryDirectory()
        a, b = (Path(cls.place.name) / f'm.{x}' for x in ('zdram', 'scout'))
        words = synthetic.tokenizer(np.random.default_rng(3))[0]
        hybrids.scout(b, a, hybrids.hybrid(a, 6, calm=True, text=words, idle=True, grams=0), idle=True, vocab=1024)
        os.environ['ZERODRAM_MODEL'] = str(a)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        os.environ.pop('ZERODRAM_MODEL') if cls.old is None else os.environ.update(ZERODRAM_MODEL=cls.old)
        super().tearDownClass()
        cls.place.cleanup()


if __name__ == '__main__':
    unittest.main()
