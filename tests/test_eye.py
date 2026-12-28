"""Pictures: the eye of a hybrid model, and what the model makes of them."""
import base64
import json
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

import numpy as np

import eyes
import hybrids
import test_server
import zerodram as zd
from test_deep import history, text
from test_engine import WAYS, largest_error, opened, same, tokens
from test_program import PROGRAM


def painted(seed, height, width, noise=40):
    rng = np.random.default_rng(seed)
    y, x = np.arange(height)[:, None, None], np.arange(width)[None, :, None]
    waves = np.sin(y / rng.uniform(5, 12) + x / rng.uniform(5, 12) + np.arange(3))
    return (127 + 60 * waves + rng.integers(-noise, noise + 1, (height, width, 3))).clip(0, 255).astype('u1')


def ppm(rgb):
    return b'P6 %d %d 255\n' % rgb.shape[1::-1] + rgb.tobytes()


def vectors(seed, *pictures):
    """Some pictures of an eye that nobody has: (rows, columns, vectors) of each."""
    rng = np.random.default_rng(seed)
    return [(r, c, (3 * rng.normal(size=(r * c, 128))).astype('f2').astype('f')) for r, c in pictures]


class Eyes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.path = Path(cls.folder.name)
        cls.model = cls.path / 'm.zdram'
        cls.source = hybrids.hybrid(cls.model, 3, share=.2, calm=True, positions=2048, text=text(6))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def eye(self, name, **shape):
        path = self.path / f'{name}.eyes'
        return path, eyes.eye(path, self.model, **shape)

    def test_against_numpy(self):
        """The engine rounds the inputs of its products to eight bits, twice if some are much larger than the others."""
        shapes = dict(), dict(dim=160, patch=16, layers=3, wide=.3), dict(heads=2, dim=128, side=1, patch=4), dict(heads=8, dim=64, side=3, most=40)
        for seed, shape in enumerate(shapes):
            path, e = self.eye('numpy', seed=seed, **shape)
            reference = eyes.EyeReference(e)
            for height, width in (64, 64), (100, 180), (300, 40):
                rgb, seen = painted(seed, height, width), []
                for way in (0, 1, 0), (zd.SCALAR, 3, 0), (zd.NEON, 2, 1):
                    with opened(self.model, *way) as m:
                        m.eye(path)
                        p = m.see(rgb)
                        self.assertTrue((p.ids < 0).all() and len(set(p.ids.tolist())) == p.rows * p.columns <= e['most'])
                        self.assertTrue(same(m.see(rgb).ids, p.ids))
                        seen.append(m.seen(p))
                with self.subTest(shape=shape, size=(height, width)):
                    self.assertTrue(same(*seen))
                    want = reference.see(rgb, p.rows, p.columns)
                    error = np.sqrt(((seen[0] - want)**2).sum(1) / (want**2).sum(1))
                    self.assertLess(np.median(error), .03)
                    self.assertLess(error.max(), .07)

    def test_as_many_as_needed(self):
        """A picture gets more vectors as long as details are lost that can be seen, but no more than allowed."""
        path, e = self.eye('sizes', dim=64, heads=2, hidden=96, layers=1, patch=16, least=64, most=1024)
        plain = np.full((900, 1300, 3), 200, 'u1')
        plain[300:600, 200:700] = 30, 90, 150
        lines = lambda step: np.where((np.arange(1200)[:, None, None] // step) % 2, 255, 0).astype('u1').repeat(1600, 1).repeat(3, 2)
        faint = 200 + lines(1) // 50
        with zd.Model(self.model, 4) as m:
            m.eye(path)
            found = {}
            for name, rgb in dict(plain=plain, small=plain[:100, :140], strip=plain[:40], wide=lines(12), close=lines(2), hair=lines(1), faint=faint).items():
                for most in 0, 300:
                    p = m.see(rgb, most)
                    self.assertEqual(p[:2] + (p.fine,), eyes.needed(e, rgb, most), (name, most))
                    found[name, most] = p.rows * p.columns, p.fine
        self.assertEqual({k for (k, most), (_, fine) in found.items() if fine and not most}, {'hair'})
        self.assertLessEqual(max(n for (_, most), (n, _) in found.items() if most), 300)
        self.assertLessEqual(found['plain', 0][0], 256)
        self.assertLessEqual(found['faint', 0][0], 256)
        self.assertGreater(found['close', 0][0], 700)

    def test_a_model_that_sees(self):
        """Pictures among the tokens against an independent evaluation: their vectors, their places, and the text after them."""
        given = vectors(1, (3, 5), (4, 2), (1, 6))
        with zd.Model(self.model, 2) as m, m.session(300) as s:
            def talk(blank):
                ids, places = list(tokens(2, 20)), []
                for i, (rows, columns, v) in enumerate(given):
                    places.append((len(ids), rows, columns, v))
                    ids += [*m.picture(v, rows, columns).ids, *tokens(3 + i, (9, 0, 40)[i])]
                want = eyes.SeeingReference(self.source, places, blank).run(ids)
                s.rewind(0)
                error = largest_error(np.concatenate([zd.run([(s, x)])[0] for x in (ids[:31], ids[31:])]), want)
                self.assertLess(np.median(error), .02)
                return s.append([7])
            before = talk(0)
            path, e = self.eye('sees', token=(9, 8, 7))
            m.eye(path)
            self.assertFalse(same(before, talk(8)))  # the n-grams of a picture are those of the token that its eye names

    def test_same_bits(self):
        """Every way to come to a token gives the same state, also through the middle of a picture."""
        given, ids = vectors(2, (8, 9), (2, 50), (31, 3)), []
        with zd.Model(self.model, 3) as m, m.session(700) as s:
            for i, (rows, columns, v) in enumerate(given):
                ids += [*tokens(i, 110), *m.picture(v, rows, columns).ids]
            ids = np.array(ids + [*tokens(9, 100)])
            want = np.concatenate([zd.run([(s, ids[i:i + 100])])[0] for i in range(0, len(ids), 100)])
        for number, way in enumerate(WAYS):
            with self.subTest(way=way), opened(self.model, *way) as m:
                for rows, columns, v in given:
                    m.picture(v, rows, columns)
                history(self, m, ids, want, np.random.default_rng(number), 2 if way[2] else 5)

    def test_remembered(self):
        """The last pictures stay, and all others as long as a conversation has them."""
        many = vectors(4, *[(64, 64)] * 5)
        with zd.Model(self.model, 2) as m, m.session(300) as s, m.session(300) as other:
            first = m.picture(many[0][2], 64, 64)
            self.assertTrue(same(m.seen(first), many[0][2]))
            want = s.append(first.ids[:200])
            copy = s.fork()
            for rows, columns, v in many[1:]:  # 16,384 tokens stay
                last = m.picture(v, rows, columns)
            self.assertTrue(same(other.append(first.ids[:200]), want))
            for x in s, other:
                x.rewind(0)
            self.assertTrue(same(other.append(first.ids[:200]), want))
            other.close()
            copy.close()
            with self.assertRaisesRegex(zd.Error, 'picture'):
                s.append(first.ids[:200])
            self.assertEqual(len(s), 0)
            s.append(last.ids[:200])
            for wrong in ([*last.ids[:7], 5], [*last.ids[:7], *last.ids[8:20]], last.ids[1:9], [-5]):  # not whole, a part is missing, no start, unknown
                s.rewind(0)
                with self.assertRaisesRegex(zd.Error, 'picture'):
                    s.append(wrong)
            s.append(tokens(1, 9))

    def test_refused(self):
        path, _ = self.eye('good')
        other = self.path / 'other.zdram'
        hybrids.hybrid(other, 8)
        data, rgb = path.read_bytes(), painted(0, 50, 60)
        with zd.Model(self.model) as m, zd.Model(other) as stranger:
            with self.assertRaisesRegex(zd.Error, 'no eye'):
                m.see(rgb)
            with self.assertRaisesRegex(zd.Error, 'another model'):
                stranger.eye(path)
            bad = self.path / 'bad.eyes'
            for at, message in (3, 'not the file'), (20, 'damaged'), (300, 'damaged'), (None, 'damaged'), (-1, 'not the file'):
                content = bytearray(data if at != -1 else data[:9000])
                if at is None:
                    content.append(0)
                elif at > 0:
                    content[at] ^= 1
                bad.write_bytes(content)
                with self.assertRaisesRegex(zd.Error, message):
                    m.eye(bad)
            content = bytearray(data)
            content[-200] ^= 1  # the numbers are checked when they are read for the first time
            bad.write_bytes(content)
            m.eye(bad)
            with self.assertRaisesRegex(zd.Error, 'damaged'):
                m.see(rgb)
            m.eye(path)
            m.see(rgb)
            stop = zd.Cancel()
            stop.set()
            with self.assertRaises(zd.Cancelled):
                m.see(painted(1, 50, 60), cancel=stop)
            for v in np.full((6, 128), np.nan, 'f'), np.full((6, 128), 1e6, 'f'):
                with self.assertRaises(zd.Error):
                    m.picture(v, 2, 3)
            for rows, columns in (0, 6), (-2, -3), (6, 0):
                with self.assertRaises(zd.Error):
                    m.dll.zd_picture(m.h, rows, columns, np.zeros((6, 128), 'f').ctypes.data, np.zeros(6, 'i8').ctypes.data) and zd.core.check(1)

    def test_program(self):
        """A picture on the command line is the first part of the message."""
        self.eye('m', token=(5, 6, 7))
        rgb = painted(5, 90, 70)
        (self.path / 'x.ppm').write_bytes(ppm(rgb))

        def answer(*options):
            r = subprocess.run([PROGRAM, 'run', self.model, '--json', '--temperature', '0', '--max-tokens', '30', '--threads', '2', *options, 'What is it?'],
                               capture_output=True, timeout=100)
            return r.returncode, r.stdout and json.loads(r.stdout), r.stderr.decode()
        code, seen, _ = answer('--image', self.path / 'x.ppm')
        self.assertEqual(code, 0)
        with zd.Model(self.model, 2) as m, m.session(400) as s:
            m.eye(self.path / 'm.eyes')
            ids = m.chat([dict(role='user', content=[m.see(rgb), 'What is it?'])])
            h, out = s.append(ids), []
            for _ in range(8):
                out.append(int(m.select(h[None], 1)[0][0, 0]))
                h = s.append(out[-1:])
            self.assertTrue(seen['text'].startswith(m.decode(out[:4]).strip()), (seen['text'], m.decode(out)))
        self.assertEqual(seen['prompt_tokens'], len(ids))
        self.assertNotEqual(answer()[1]['text'], seen['text'])
        for options, message in ((('--image', self.path / 'nothing.ppm'), 'nothing.ppm'), (('--no-eyes', '--image', self.path / 'x.ppm'), 'cannot see')):
            code, _, error = answer(*options)
            self.assertNotEqual(code, 0)
            self.assertIn(message, error)


class Seeing(unittest.TestCase):
    """The server."""
    start, call, json, get = (classmethod(getattr(test_server.Server, k).__func__) for k in ('start', 'call', 'json', 'get'))
    options = '--sessions', '4'

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.model = cls.folder.name + '/m.zdram'
        hybrids.hybrid(cls.model, 6, calm=True, text=text(6), positions=4096)
        eyes.eye(cls.folder.name + '/m.eyes', cls.model)
        cls.process = cls.start()

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.communicate(timeout=20)
        cls.folder.cleanup()
        assert cls.process.returncode == 0

    def show(self, rgb, **head):
        return self.json(raw=ppm(rgb), path='/see', head={'Content-Type': 'application/octet-stream'} | {k.replace('_', '-'): v for k, v in head.items()})

    @staticmethod
    def ask(*parts, before=(), **k):
        content = [dict(type='text', text=p) if ' ' in p else dict(type='image_url', image_url=dict(url=p)) for p in parts]
        return dict(messages=[*before, dict(role='user', content=content)], max_tokens=30, temperature=0) | k

    def test_pictures(self):
        self.assertTrue(self.get('/engine')['settings']['eyes'])
        rgb = painted(7, 120, 90)
        seen = self.show(rgb)
        self.assertEqual((seen['tokens'], seen['fine']), (seen['rows'] * seen['columns'] + 2, False))
        self.assertEqual(self.show(rgb), seen)
        self.assertLessEqual(self.show(painted(8, 400, 400), X_Most='64')['tokens'], 66)
        inside = 'data:image/x-portable-pixmap;base64,' + base64.b64encode(ppm(rgb)).decode()
        a, b = (self.json(self.ask(url, 'What is it?')) for url in (seen['name'], inside))
        blind = self.json(self.ask('What is it?'))
        words = lambda r: r['choices'][0]['message']['content']
        self.assertEqual(words(a), words(b))
        self.assertEqual(a['usage']['prompt_tokens'], blind['usage']['prompt_tokens'] + seen['tokens'])
        again = self.ask('And what else?', before=[*self.ask(seen['name'], 'What is it?')['messages'], dict(role='assistant', content=words(a))])
        self.assertGreater(self.json(again)['usage']['prompt_tokens_details']['cached_tokens'], seen['tokens'])
        count = self.json(dict(messages=self.ask(seen['name'], 'What is it?')['messages']), '/engine/tokens')
        self.assertEqual(count['prompt_tokens'], a['usage']['prompt_tokens'])
        # One short answer of a model that knows nothing may be the same for two pictures.
        other = self.show(255 - painted(8, 120, 90) // 4)['name']
        answers = {tuple(words(self.json(self.ask(*x, q, max_tokens=60))) for q in ('What is it?', 'What do you see?', 'Tell me more of it'))
                   for x in ((), (seen['name'],), (other,))}
        self.assertEqual(len(answers), 3)

    def test_together(self):
        """Pictures and answers at the same time."""
        want = {i: self.show(painted(i, 100 + i, 130))['name'] for i in range(20, 26)}
        words = {i: self.json(self.ask(n, 'What is it?'))['choices'] for i, n in want.items()}
        failed = []

        def visit(i):
            for _ in range(3):
                if self.show(painted(i, 100 + i, 130))['name'] != want[i] or self.json(self.ask(want[i], 'What is it?'))['choices'] != words[i]:
                    failed.append(i)
        crew = [threading.Thread(target=visit, args=(i,)) for i in want]
        for t in crew:
            t.start()
        for t in crew:
            t.join()
        self.assertEqual(failed, [])

    def test_refused(self):
        unknown = 'zerodram:4x4-0123456789abcdef'
        status, content = self.call(self.ask(unknown, 'What is it?'))
        self.assertEqual((status, json.loads(content)['error']['code']), (409, 'unknown_picture'))
        for url in 'http://example.org/a.png', 'zerodram:x', 'data:image/png;base64,#', 'data:image/png,abc', '/etc/hosts':
            with self.subTest(url=url):
                self.assertEqual(self.call(self.ask(url, 'What is it?'))[0], 400)
        for part in dict(type='image_url'), dict(type='image_url', image_url=dict()), dict(type='sound', url='a'), 'text':
            with self.subTest(part=part):
                self.assertEqual(self.call(dict(messages=[dict(role='user', content=[part])]))[0], 400)
        name = self.show(painted(9, 60, 60))['name']
        body = self.ask(name, 'What is it?')
        body['messages'][0]['role'] = 'assistant'
        self.assertEqual(self.call(body)[0], 400)
        for raw in b'', b'P6', b'P6 9 9 255\n1234', b'P6 99999999 99999999 255\n', os.urandom(500):
            with self.subTest(raw=raw[:30]):
                self.assertGreaterEqual(self.call(raw=raw, path='/see', head={'Content-Type': 'application/octet-stream'})[0], 400)
        self.assertEqual(self.call(self.ask('Is it well?'))[0], 200)

    def test_another_model(self):
        """It has not seen anything, and may have no eye."""
        name = self.show(painted(10, 80, 80))['name']
        want = self.json(self.ask(name, 'What is it?'))['choices']
        blind = Path(self.folder.name) / 'blind.zdram'
        hybrids.hybrid(blind, 7, calm=True, text=text(6))

        def use(file):
            self.json(dict(model=file), '/engine')
            for _ in range(400):
                if (now := self.get('/engine'))['model'] and not now.get('opening'):
                    return now['settings']['eyes']
                threading.Event().wait(.05)
            self.fail('it does not open')
        self.assertFalse(use('blind.zdram'))
        self.assertEqual(self.call(self.ask(name, 'What is it?'))[0], 400)
        self.assertEqual(self.call(raw=ppm(painted(10, 80, 80)), path='/see')[0], 400)
        self.assertTrue(use('m.zdram'))
        self.assertEqual(self.call(self.ask(name, 'What is it?'))[0], 409)
        self.assertEqual(self.show(painted(10, 80, 80))['name'], name)
        self.assertEqual(self.json(self.ask(name, 'What is it?'))['choices'], want)


if __name__ == '__main__':
    unittest.main()
