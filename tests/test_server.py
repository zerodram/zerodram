"""The server: answers do not depend on what else runs, streams, limits, wrong requests, hang-ups, separate owners.
ZERODRAM_MODEL: a real weight file instead of a small random one. ZERODRAM_PROGRAM: another build."""
import ctypes as C
import functools
import http.client
import http.server
import itertools
import json
import mmap
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import zerodram as zd
import synthetic
from test_program import PROGRAM, TEXT, follow, pick, write_model
from zerodram.text import deepseek, glimmer, harmony

LOCAL = b'Host: localhost\r\n'


def resident(path):
    """macOS: the share of a file that is in memory."""
    with open(path, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        view = np.frombuffer(m, np.uint8)
        pages = np.zeros(-(-len(view) // mmap.PAGESIZE), np.uint8)
        failed = C.CDLL(None).mincore(C.c_void_p(view.ctypes.data), C.c_size_t(len(view)), C.c_void_p(pages.ctypes.data))
        del view
    if failed:
        raise OSError('no numbers about this file')
    return float((pages & 1).mean())


class Server(unittest.TestCase):
    options = ()

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.model = os.environ.get('ZERODRAM_MODEL') or write_model(cls.dir.name + '/m.zdram')
        cls.process = cls.start('--sessions', '6')
        cls.kinds = [dict(temperature=0)] * 8 + [dict(temperature=.8, seed=i) for i in range(8)]
        cls.single = [cls.answer(cls.ask(q, **k)) for q, k in zip(TEXT * 2, cls.kinds)]

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        log = cls.process.communicate(timeout=20)[1].decode()
        cls.dir.cleanup()
        assert cls.process.returncode == 0, (cls.process.returncode, log[-6000:])

    @classmethod
    def start(cls, *args, env=None):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            cls.port = s.getsockname()[1]
        options = [cls.model if o == 'itself' else o for o in cls.options]
        p = subprocess.Popen([PROGRAM, 'serve', cls.model, '--port', str(cls.port), '--threads', '2', *options, *args], stdin=subprocess.PIPE if '--tied' in args else None,  # it ends with this pipe
                             stderr=subprocess.PIPE, env=dict(os.environ, **env or {}))
        for _ in range(400):
            try:
                socket.create_connection(('127.0.0.1', cls.port), 1).close()
                return p
            except OSError:
                time.sleep(.05)
                if p.poll() is not None:
                    raise RuntimeError(p.stderr.read())
        raise RuntimeError('no answer')

    @classmethod
    def call(cls, body=None, path='/v1/chat/completions', method='POST', head=None, raw=None):
        """Status and content."""
        c = http.client.HTTPConnection('127.0.0.1', cls.port, timeout=60)
        if raw is None and body is not None:
            raw = json.dumps(body)
        try:
            c.request(method, path, raw, {'Content-Type': 'application/json', **(head or {})})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    @classmethod
    def json(cls, *args, **k):
        status, content = cls.call(*args, **k)
        assert status == 200, (status, content)
        return json.loads(content)

    @classmethod
    def get(cls, path):
        return cls.json(None, path, 'GET')

    @staticmethod
    def ask(question, **k):
        return dict(messages=[dict(role='user', content=question)], max_tokens=40) | k

    @classmethod
    def answer(cls, body):
        return cls.json(body)['choices'][0]['message']['content']

    def raw(self, content):
        """What the server sends back until it closes the connection or pauses for a second."""
        with socket.create_connection(('127.0.0.1', self.port), 5) as s:
            s.sendall(content)
            s.settimeout(1)
            out = b''
            try:
                while part := s.recv(9999):
                    out += part
            except (socket.timeout, ConnectionResetError):
                pass
            return out

    def test_many_at_once(self):
        out = [None] * 16

        def job(i):
            out[i] = self.answer(self.ask(TEXT[i % 8], **self.kinds[i]))

        for _ in range(3):
            threads = [threading.Thread(target=job, args=(i,)) for i in range(16)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(out, self.single)
        self.assertNotEqual(self.single[:8], self.single[8:])

    def test_tokens(self):
        """The number of tokens of texts, and of a conversation before the answer."""
        for more in {}, dict(reasoning_effort='high'):
            talk = [dict(role='system', content='Be kind.'), dict(role='user', content=TEXT[0]), dict(role='assistant', content='x'), dict(role='user', content='And?')]
            out = self.json(dict(messages=talk, texts=TEXT[:3] + ['', 'a\0b']) | more, '/engine/tokens')
            with zd.Model(self.model) as m:
                self.assertEqual(out['tokens'], [len(m.encode(x)) for x in TEXT[:3] + ['', 'a\0b']])
            self.assertEqual(out['prompt_tokens'], self.json(dict(messages=talk, max_tokens=1) | more)['usage']['prompt_tokens'])
        self.assertEqual(self.json(dict(texts=[]), '/engine/tokens'), dict(tokens=[]))
        for bad in dict(texts='a'), dict(texts=[1]), dict(messages=[]), dict(messages=[dict(role='x', content='y')]):
            self.assertEqual(self.call(bad, '/engine/tokens')[0], 400, bad)
        self.assertEqual(self.call(None, '/engine/tokens', 'GET')[0], 405)

    def test_prompt_is_understood(self):
        with zd.Model(self.model) as m:
            for sent, seen in [(q, q) for q in TEXT + ['x' * 300]] + [('\ud83e', '\ufffd'), ('a\0b', None)]:
                usage = self.json(self.ask(sent, max_tokens=1))['usage']
                if seen:
                    want = len(m.chat([dict(role='user', content=seen)]))
                    self.assertEqual(usage['prompt_tokens'], want, seen[:20])
                self.assertEqual((usage['completion_tokens'], usage['total_tokens']), (1, usage['prompt_tokens'] + 1))

    def test_stream(self):
        body = self.ask(TEXT[2], temperature=0, stream=True, stream_options=dict(include_usage=True))
        status, content = self.call(body)
        events = [e.removeprefix('data: ') for e in content.decode().split('\n\n') if e]
        self.assertEqual((status, events[-1]), (200, '[DONE]'))
        *parts, end, usage = map(json.loads, events[:-1])
        text = ''.join(p['choices'][0]['delta'].get('content', '') for p in [*parts, end])
        self.assertEqual(text, self.single[2])
        self.assertIn(end['choices'][0]['finish_reason'], ('stop', 'length'))
        self.assertEqual(usage['choices'], [])
        self.assertGreater(usage['usage']['completion_tokens'], 0)

    def test_progress(self):
        """How much of a long question has been read."""
        body = self.ask('word ' * 60, stream=True, max_tokens=2, stream_options=dict(include_progress=True), user='new')
        events = [json.loads(e[6:]) for e in self.call(body)[1].decode().split('\n\n') if e and e[6:] != '[DONE]']
        steps = [e['progress'] for e in events if 'progress' in e]
        self.assertTrue(all(0 <= s['done'] < s['total'] for s in steps), steps)
        self.assertEqual([s['done'] for s in steps], sorted(s['done'] for s in steps))
        self.assertTrue(all(e['choices'] for e in events if 'progress' not in e))

    def test_reuse_and_owners(self):
        """The next question of a chat uses the tokens of the last one, but only for the same user."""
        question = dict(role='user', content='A longer question, so that some of it can be used again. ' + TEXT[0])
        first = self.answer(dict(messages=[question], max_tokens=40, temperature=0))
        chat = [question, dict(role='assistant', content=first), dict(role='user', content='Go on.')]
        body = dict(messages=chat, max_tokens=20, temperature=0)
        stranger = body | dict(user='someone else')
        same, other, again = (self.json(b) for b in (body, stranger, stranger))
        cached = lambda r: r['usage']['prompt_tokens_details']['cached_tokens']
        self.assertGreater(cached(same), 30)
        self.assertEqual(cached(other), 0)
        self.assertGreater(cached(again), 30)
        for r in (other, again):
            self.assertEqual(r['choices'][0]['message'], same['choices'][0]['message'])

    def test_only_read(self):
        """No tokens: the text is read, so the next one that begins like it needs less time."""
        text = 'Some words that are known before the question. ' * 6
        cached = lambda r: r['usage']['prompt_tokens_details']['cached_tokens']
        for stream in (False, True):
            body = dict(messages=[dict(role='user', content=text)], max_tokens=0, user=f'early {stream}', temperature=0)
            if stream:
                events = self.call(body | dict(stream=True, stream_options=dict(include_usage=True)))[1].decode().split('\n\n')
                self.assertEqual(json.loads(events[-4][6:])['choices'][0]['finish_reason'], 'length')
                early = json.loads(events[-3][6:])
            else:
                early = self.json(body)
                self.assertEqual((early['choices'][0]['message']['content'], early['choices'][0]['finish_reason']), ('', 'length'))
            self.assertEqual(early['usage']['completion_tokens'], 0)
            again, first, other = (self.json(b) for b in (body, self.ask(text + TEXT[0], temperature=0, user=body['user']),
                                                          self.ask(text + TEXT[0], temperature=0, user=f'late {stream}')))
            self.assertEqual(cached(again), early['usage']['prompt_tokens'] - 1)
            self.assertGreater(cached(first), early['usage']['prompt_tokens'] - 20)
            self.assertEqual(cached(other), 0)
            self.assertEqual(first['choices'], other['choices'])

    def test_open_message(self):
        """A question that is still being written can be read. The whole one goes on from there, and gets the same answer."""
        text = 'Some words that are known before the question. ' * 6
        cached = lambda r: r['usage']['prompt_tokens_details']['cached_tokens']
        talk = lambda s: dict(messages=[dict(role='user', content=s)], user='slow')
        count = lambda s, **more: self.json(talk(s) | more, '/engine/tokens')
        self.assertNotIn('known', count(text))
        self.assertEqual(count(text, known=True)['known'], 0)
        early = self.json(talk(text) | dict(continue_final_message=True, max_tokens=0))
        still = count(text, known=True, continue_final_message=True)
        self.assertEqual(early['usage']['prompt_tokens'], still['prompt_tokens'])
        self.assertLess(still['prompt_tokens'], count(text)['prompt_tokens'])  # it has no end yet
        self.assertGreater(still['known'], still['prompt_tokens'] - 20)
        self.assertEqual(count(text, known=True, user='another')['known'], 0)
        known = count(text + TEXT[0], known=True)['known']
        self.assertGreater(known, still['prompt_tokens'] - 20)
        whole, other = (self.json(self.ask(text + TEXT[0], temperature=0, user=user)) for user in ('slow', 'other'))
        self.assertEqual((cached(whole), cached(other)), (known, 0))
        self.assertEqual(whole['choices'], other['choices'])
        # With an answer that is wanted, a message of the user has an end.
        self.assertEqual(self.json(talk(text) | dict(continue_final_message=True, max_tokens=1))['usage']['prompt_tokens'], count(text)['prompt_tokens'])

    def test_go_on(self):
        """An answer that was cut goes on where it ended."""
        question = dict(role='user', content=TEXT[1])
        with zd.Model(self.model) as m:
            for begin in ('Once upon', 'a\n\n1.'):
                ids = np.concatenate([m.chat([question]), m.encode(begin)])
                talk = [question, dict(role='assistant', content=begin)]
                got = self.json(dict(messages=talk, continue_final_message=True, max_tokens=20, temperature=0))
                self.assertEqual(got['usage']['prompt_tokens'], len(ids))
                self.assertEqual(got['choices'][0]['message']['content'], m.decode(follow(m, ids, 0, 0, 20)[len(ids):]))
                plain = self.json(dict(messages=talk, max_tokens=1))
                self.assertEqual(plain['usage']['prompt_tokens'], len(m.chat(talk)))

    def test_ends(self):
        text = self.single[4]
        word = next(text[i:i + 3] for i in range(len(text) // 2, len(text) - 3) if text[i:i + 3].isascii())
        choice = self.json(self.ask(TEXT[4], temperature=0, stop=[word]))['choices'][0]
        self.assertEqual((choice['message']['content'], choice['finish_reason']), (text[:text.find(word)], 'stop'))
        short = self.json(self.ask(TEXT[0], temperature=0, max_tokens=5))
        self.assertLessEqual(short['usage']['completion_tokens'], 5)
        plain = self.json(dict(prompt='Once upon a time', max_tokens=8, temperature=0), '/v1/completions')
        self.assertEqual(plain['object'], 'text_completion')

    def test_other_pages(self):
        self.assertTrue(self.get('/v1/models')['data'][0]['id'])
        self.assertEqual(self.get('/health')['memory']['weights_held'] > 0, '--memory' in self.options)
        self.assertIn(b'<!doctype html>', self.call(None, '/', 'GET')[1])
        about = self.get('/engine')
        self.assertEqual(about['model']['file'], Path(self.model).name)
        self.assertEqual([about['work']['tokens'] > 0, about['opening'], about['fixed']], [True, False, False])
        self.assertIn(dict(file=Path(self.model).name, bytes=os.path.getsize(self.model)), self.get('/engine/models')['models'])

    def test_view(self):
        """Pages that a model has written run in a frame that cannot reach anything."""
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        self.addCleanup(c.close)
        for path, web in ('/view', False), ('/view/web', True):  # the second one lets pictures, letters and styles in, for a page that somebody has allowed to
            c.request('GET', path)
            r = c.getresponse()
            self.assertEqual((r.status, b'document.write' in r.read()), (200, True))
            policy = r.getheader('Content-Security-Policy')
            for rule in ('sandbox allow-scripts;', "default-src 'none'", "form-action 'none'", "frame-ancestors 'self'"):
                self.assertIn(rule, policy)
            self.assertNotIn('connect-src', policy)
            self.assertNotIn('http:', policy)
            self.assertEqual(policy.count('https:'), 5 * web)
            self.assertEqual((r.getheader('Referrer-Policy'), self.call({}, path)[0]), ('no-referrer', 405))

    def test_refused_requests(self):
        body = lambda **k: dict(body=self.ask('a', **k))
        message = lambda **m: dict(body=dict(messages=[m]))
        head = lambda **h: dict(body=self.ask('a'), head={k.replace('_', '-'): v for k, v in h.items()})
        for name, status, args in (
                ('not JSON', 400, dict(raw='{')),
                ('deep JSON', 400, dict(raw='[' * 100000)),
                ('no messages', 400, dict(body={})),
                ('wrong role', 400, message(role='x', content='a')),
                ('image', 400, message(role='user', content=[dict(type='image_url')])),
                ('temperature', 400, body(temperature=9)),
                ('several answers', 400, body(n=2)),
                ('tools', 400, body(tools=[{}])),
                ('too long', 400, dict(body=self.ask('word ' * 9000))),
                ('unknown page', 404, dict(body={}, path='/x')),
                ('a link, but this is no program with a window', 404, dict(body=dict(link='https://example.com/'), path='/visit')),
                ('method', 405, dict(method='GET')),
                ('other site', 403, head(Origin='http://evil.example')),
                ('no origin', 403, head(Origin='null')),
                ('rebinding', 403, head(Host=f'evil.example:{self.port}')),
                ('form', 415, head(Content_Type='text/plain')),
                ('huge', 413, dict(raw='', head={'Content-Length': '99999999'}))):
            with self.subTest(name):
                got, content = self.call(**args)
                self.assertEqual(got, status, content[:200])
                self.assertIn(b'error', content)
                if name == 'too long':
                    self.assertEqual(json.loads(content)['error']['code'], 'context_length_exceeded')

    def test_refused_http(self):
        get, post = b'GET / HTTP/1.1\r\n', b'POST /v1/completions HTTP/1.1\r\n'
        for name, status, content in (
                ('bad line', b'400', b'hello\r\n\r\n'),
                ('long header', b'431', get + LOCAL + b'A: ' + b'a' * 20000 + b'\r\n\r\n'),
                ('chunked body', b'411', post + LOCAL + b'Transfer-Encoding: chunked\r\n\r\n'),
                ('two lengths', b'400', post + LOCAL + b'Content-Length: 1\r\nContent-Length: 2\r\n\r\n'),
                ('folded header', b'400', get + LOCAL + b' x\r\n\r\n'),
                ('no host', b'403', get + b'\r\n')):
            with self.subTest(name):
                self.assertEqual(self.raw(content).split()[1], status)
        health = b'GET /health HTTP/1.1\r\n' + LOCAL
        both = self.raw(health + b'\r\n' + health + b'Connection: close\r\n\r\n')
        self.assertEqual(both.count(b'HTTP/1.1 200'), 2)

    def test_hang_up(self):
        """An answer that nobody reads stops."""
        body = self.ask('Write a very long story.', max_tokens=400, temperature=1, seed=1, stream=True)
        body = json.dumps(body).encode()
        with socket.create_connection(('127.0.0.1', self.port)) as s:
            s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\n' + LOCAL + b'Content-Type: application/json\r\n'
                      b'Content-Length: %d\r\n\r\n' % len(body) + body)
            s.recv(2000)
        for _ in range(100):
            if not self.get('/health')['sessions']['active']:
                break
            time.sleep(.05)
        else:
            self.fail('still writing')
        self.assertEqual(self.answer(self.ask(TEXT[7], temperature=0)), self.single[7])


class Drafted(Server):
    """All tests with a draft model."""
    options = '--draft', 'itself'


class Limited(Server):
    """All tests with weights and conversations on the disk."""
    options = '--memory', '1'


class Thoughts(Server):
    """All tests with a model that thinks before its answer if it is asked to."""

    @classmethod
    def setUpClass(cls):
        cls.old, os.environ['ZERODRAM_MODEL'] = os.environ.get('ZERODRAM_MODEL'), ''
        cls.folder = tempfile.TemporaryDirectory()
        os.environ['ZERODRAM_MODEL'] = path = cls.folder.name + '/thinks.zdram'
        text = synthetic.tokenizer(np.random.default_rng(5), modern=True, frames=deepseek('<|im_start|>', '<|im_end|>'))
        synthetic.compact(path, seed=3, kv=1, calm=True, text=text[0])  # one that ends its thoughts now and then
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        os.environ.pop('ZERODRAM_MODEL') if cls.old is None else os.environ.update(ZERODRAM_MODEL=cls.old)
        super().tearDownClass()
        cls.folder.cleanup()

    @staticmethod
    def trial(m, ids):
        """What the answer would be if the thoughts ended here: a short one, without spaces and signs."""
        ids, out = [int(t) for t in ids] + m.encode('</think>\n\n', special=True).tolist() + m.encode('Final answer:').tolist(), []
        with m.session(len(ids) + 30) as session:
            h = session.append(ids)
            while len(out) < 24 and '\n' not in m.decode(out):
                t = int(m.select(h, 1)[0][0][0])
                if 994 <= t < 997 or t > 1001:
                    break
                out.append(t)
                h = session.append([t])
        text = m.decode_bytes(out).split(b'\n')[0]
        return bytes(c for c in text.lower() if c >= 128 or chr(c).isalnum() or chr(c) in '-.,/').rstrip(b'.,-/')

    @staticmethod
    def plain(m, ids, seed, most, budget=0, settle=False):
        """The text of an answer. When it stops inside of its thoughts, or when they have taken long enough, the answer itself follows. What
        tells the model that is no part of the text. settle: they have taken long enough when three short answers beside them were the same."""
        last = lambda t: 994 <= t < 997 or t > 1001
        opens, closes = (int(m.encode(x, special=True)[0]) for x in ('<think>', '</think>'))
        over, hint = '</think>\n\n', 'Considering the limited time by the user, I have to give the solution based on the thinking directly now.\n'
        ids, out, text, count, used, tried, same, would = [int(t) for t in ids], [], '', 0, 0, 0, 0, None
        musing = [t for t in ids if t in (opens, closes)][-1:] == [opens]
        session = m.session(len(ids) + most + 60)
        h, fed = session.append(ids), len(ids)
        while count < most:
            h = session.append(ids[fed:]) if fed < len(ids) else h
            fed = len(ids)
            t = pick(m, h, len(ids), 2, seed, 1000, 1)
            count += 1
            end = last(t)
            if end and not musing:
                break
            if not end:
                ids, out = [*ids, t], [*out, t]
                musing = musing and t != closes
                used += musing
            so_far, late = text + m.decode(out), used - budget
            line, full = so_far.endswith('\n'), so_far[-1:] in ('.', '!', '?') and not so_far[-2:-1].isdigit()
            if settle and musing and used >= tried + 64 and (not budget or used < budget) and (line or full and used >= tried + 88):
                tried, says = used, Thoughts.trial(m, ids)
                if says:
                    same, would = same + 1 if says == would else 1, says
                    if same >= 3 and not 0 < budget <= tried + 49:
                        budget, late = tried + 49, -49
            if musing and (end or budget and late >= 0 and (line or full and late >= budget // 16 + 16 or late >= budget // 8 + 32)):
                new = [] if line else m.encode('\n' if end else '\n\n').tolist()
                new += ([] if end else m.encode(hint).tolist()) + m.encode(over, special=True).tolist()
                ids, count, musing = ids + [int(t) for t in new], count + len(new), False
                text, out = text + m.decode(out) + over, []
        session.close()
        return text + m.decode(out)

    def test_long_thoughts(self):
        """After some tokens of thoughts the answer begins, also when the model shall think briefly, with a sentence of its own at the beginning."""
        talk, some = [dict(role='user', content='A')], 0
        with zd.Model(self.model) as m:
            for effort, quick in (('high', ''), ('low', 'I will work through this step by step, write every step only once, check the result once, and then answer.\n')):
                ids = m.encode(f'<|im_start|><｜User｜>A<｜Assistant｜><think>{quick}', special=True)
                for seed in range(12):
                    first, found, rest = self.plain(m, ids, seed, 200, 20).partition('</think>')
                    body = dict(messages=talk, max_tokens=200, temperature=2, top_k=1000, top_p=1, seed=seed, reasoning_effort=effort, thinking_budget=20)
                    got = self.json(body)['choices'][0]['message']
                    self.assertTrue(found, (effort, seed))
                    self.assertEqual((got.get('reasoning_content', ''), got['content']), (first, rest.lstrip('\n')), (effort, seed))
                    some += bool(got['content'])
        self.assertGreater(some, 6)

    def test_settled_thoughts(self):
        """Beside long thoughts short answers are written, and when three of them in a row are the same the thoughts end. This never depends on what others
        ask at the same time."""
        text = synthetic.tokenizer(np.random.default_rng(5), modern=True, frames=deepseek('<|im_start|>', '<|im_end|>'))
        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as pool:
            class Other(Server):  # with a model whose short answers are often the same
                model = folder + '/settles.zdram'
            synthetic.compact(Other.model, seed=2, kv=1, calm=True, text=text[0])
            process = Other.start('--sessions', '6')
            try:
                ask = lambda seed: Other.json(dict(messages=[dict(role='user', content='A')], max_tokens=380, temperature=2, top_k=1000, top_p=1, reasoning_effort='high', settle=True, seed=seed))
                alone = [ask(seed) for seed in range(40)]
                self.assertEqual([x['choices'] for x in pool.map(ask, range(40))], [x['choices'] for x in alone])
                tries, ends = ([x['zerodram'].get(name, 0) for x in alone] for name in ('tries', 'settled'))
                self.assertGreater(sum(ends), 1)
                with zd.Model(Other.model) as m:
                    ids = m.encode('<|im_start|><｜User｜>A<｜Assistant｜><think>', special=True)
                    for seed in sorted([i for i in range(40) if tries[i]], key=lambda i: -ends[i])[:7]:
                        first, _, rest = self.plain(m, ids, seed, 380, 0, True).partition('</think>')
                        message = alone[seed]['choices'][0]['message']
                        self.assertEqual((message.get('reasoning_content', ''), message['content']), (first, rest.lstrip('\n')), seed)
            finally:
                process.terminate()
                process.communicate(timeout=20)

    def test_thoughts(self):
        """The prompt, and the two parts of the answer, against a plain implementation."""
        user, talk = '<｜User｜>', [dict(role='user', content='A'), dict(role='assistant', content='x</think>\n\nB'), dict(role='user', content='C')]
        both, quick = 0, 'I will work through this step by step, write every step only once, check the result once, and then answer.\n'
        with zd.Model(self.model) as m:
            for effort, begin in ((None, '</think>'), ('none', '</think>'), ('low', '<think>' + quick), ('high', '<think>')):
                prompt = f'<|im_start|>{user}A<｜Assistant｜></think>B<|im_end|>{user}C<｜Assistant｜>{begin}'
                ids = m.encode(prompt, special=True)
                for seed in range(200 if begin != '</think>' else 10):
                    text = self.plain(m, ids, seed, 40)
                    first, found, rest = text.partition('</think>') if begin != '</think>' else ('', '', text)
                    if seed >= 10 and not (found and first and rest):  # rare in the answers of a random model
                        continue
                    want = (first, rest.lstrip('\n') if found else rest)
                    both += bool(found and first and rest)
                    body = dict(messages=talk, max_tokens=40, temperature=2, top_k=1000, top_p=1, seed=seed)
                    body |= {} if effort is None else dict(reasoning_effort=effort)
                    answer = self.json(body)
                    self.assertEqual(answer['usage']['prompt_tokens'], len(ids))
                    got = answer['choices'][0]['message']
                    self.assertEqual((got.get('reasoning_content', ''), got['content']), want)
                    parts = [json.loads(e[6:]) for e in self.call(body | dict(stream=True))[1].decode().split('\n\n')[:-2]]
                    parts = [p['choices'][0]['delta'] for p in parts]
                    self.assertEqual(tuple(''.join(p.get(k, '') for p in parts) for k in ('reasoning_content', 'content')), want)
            for effort, begin in ((None, '</think>'), ('high', '<think>\n</think>\n\n')):  # an answer that goes on has no thoughts
                ids = m.encode(f'<|im_start|>{user}A<｜Assistant｜>{begin}B', special=True)
                body = dict(messages=talk[:2], continue_final_message=True, max_tokens=20, temperature=0)
                body |= {} if effort is None else dict(reasoning_effort=effort)
                got = self.json(body)
                self.assertEqual(got['usage']['prompt_tokens'], len(ids))
                self.assertEqual(got['choices'][0]['message'],
                                 dict(role='assistant', content=m.decode(follow(m, ids, 0, 0, 20, last=lambda t: 994 <= t < 997 or t > 1001)[len(ids):])))
        self.assertGreater(both, 2)


class Exchange(unittest.TestCase):
    """Models and limits change while the server runs."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        write_model(self.dir / 'a.zdram')
        write_model(self.dir / 'b.zdram', seed=4)
        text = synthetic.tokenizer(np.random.default_rng(3))[0]
        synthetic.large(self.dir / 'c.zdram', seed=5, text=text)
        (self.dir / 'broken.zdram').write_bytes(b'nothing')
        Server.model = str(self.dir)
        self.process = Server.start('--context', '400')
        self.addCleanup(self.close)
        self.want = {}
        for name in 'abc':
            with zd.Model(self.dir / f'{name}.zdram') as m:
                k = m.chat([dict(role='user', content=TEXT[0])])
                self.want[name] = m.decode(follow(m, k, 0, 0, 40)[len(k):])

    def close(self):
        self.process.terminate()
        log = self.process.communicate(timeout=20)[1].decode()
        self.assertEqual(self.process.returncode, 0, log[:9000])

    def change(self, status=200, **k):
        got, content = Server.call(k, '/engine')
        self.assertEqual(got, status, content)
        return json.loads(content)

    def answer(self, **k):
        return Server.call(Server.ask(TEXT[0], temperature=0, **k))

    def test_change(self):
        about = Server.get('/engine')
        self.assertEqual((about['model'], about['opening']), (None, False))
        self.assertEqual([x['file'] for x in Server.get('/engine/models')['models']], ['a.zdram', 'b.zdram', 'broken.zdram', 'c.zdram'])
        self.assertEqual(self.answer()[0], 503)
        for name in 'abcab':
            about = self.change(model=f'{name}.zdram')
            self.assertEqual(about['model']['file'], f'{name}.zdram')
            self.assertEqual(json.loads(self.answer()[1])['choices'][0]['message']['content'], self.want[name])
        for status, k in ((404, dict(model='d.zdram')), (404, dict(model='../a.zdram')), (400, dict(model='broken.zdram')),
                          (400, dict(memory=1000)), (400, dict(skip=.5)), (400, dict(prefer=9)), (400, dict(prefer=1)), (400, dict(threads=-1)), (400, dict(memory='x'))):
            with self.subTest(k):
                self.change(status, **k)
                self.assertEqual(Server.get('/engine')['model']['file'], 'b.zdram')
                self.assertEqual(json.loads(self.answer()[1])['choices'][0]['message']['content'], self.want['b'])
        for power in ('cool', 'auto', 'full'):  # this needs no other model
            about = self.change(power=power)
            self.assertIn(about['settings']['power'], (power, ''))
            self.assertGreater(about['work']['answers'], 0)
            self.assertEqual(json.loads(self.answer()[1])['choices'][0]['message']['content'], self.want['b'])
        self.change(400, power='much')
        settings = self.change(memory=10**6)['settings']
        self.assertEqual(settings['memory'], settings['least'])
        self.assertEqual(json.loads(self.answer()[1])['choices'][0]['message']['content'], self.want['b'])
        self.assertEqual(self.change(memory=0, context=300)['settings']['context'], 300)

    @unittest.skipUnless(sys.platform == 'darwin', 'elsewhere the engine has copies of its own')
    def test_closed_models_leave(self):
        """When a model is opened, the pages of the others leave the memory, and when the server ends, those of all: the system would rather
        pack the memory of other programs. A file that another program has open keeps them."""
        a, b, c = (self.dir / f'{name}.zdram' for name in 'abc')
        self.change(model='a.zdram')
        self.assertEqual(self.answer()[0], 200)
        self.assertEqual([resident(b), resident(c)], [0, 0])
        self.assertGreater(resident(a), .5)
        with zd.Model(b):
            b.read_bytes()
            self.change(model='c.zdram')
            self.assertEqual(resident(a), 0)
            self.assertGreater(resident(b), .9)
        self.change(model='c.zdram', context=300)  # the same model stays
        self.assertEqual(self.answer()[0], 200)
        self.assertEqual(resident(b), 0)
        self.assertGreater(resident(c), .5)
        self.process.terminate()
        self.process.wait(20)
        self.assertEqual([resident(x) for x in (a, b, c)], [0, 0, 0])

    def test_channels(self):
        """Thoughts that are messages of another channel, as gpt-oss writes them, or for another reader, as Muse Glimmer does, come like
        those of other models."""
        for muse in False, True:
            with self.subTest(muse=muse):
                self.channels('muse.zdram' if muse else 'd.zdram', muse, glimmer() if muse else harmony())

    def channels(self, name, muse, texts):
        synthetic.harmonic(self.dir / name, np.random.default_rng(1), muse=muse)
        self.assertEqual(self.change(model=name, context=1000 if muse else 400)['model']['thoughts'], 'choice')
        talk = [dict(role='user', content='hi')]
        for more, want in (({}, ('', 'xy')), (dict(reasoning_effort='high'), ('xy', 'xy')), (dict(reasoning_effort='none'), ('', 'xy')),
                           (dict(reasoning_effort='high', continue_final_message=True, messages=[*talk, dict(role='assistant', content='x')]), ('', 'y')),
                           (dict(reasoning_effort='high', messages=[*talk, dict(role='assistant', content='xy</think>xy'), *talk]), ('xy', 'xy'))):
            with self.subTest(**more):
                body = dict(messages=talk, temperature=0, max_tokens=40) | more
                got = json.loads(Server.call(body)[1])['choices'][0]
                self.assertEqual((got['message'].get('reasoning_content', ''), got['message']['content'], got['finish_reason']), (*want, 'stop'))
                parts = [json.loads(e[6:]) for e in Server.call(body | dict(stream=True))[1].decode().split('\n\n')[:-2]]
                parts = [p['choices'][0]['delta'] for p in parts]
                self.assertEqual(tuple(''.join(p.get(k, '') for p in parts) for k in ('reasoning_content', 'content')), want)
        # How much it shall think stands at the beginning.
        with zd.Model(self.dir / name) as m:
            for effort, first, last in (('none', 0, 7), ('low', 0, 8), ('high', 9, 8)):
                want = len(m.encode(texts[first] + texts[3] + 'hi' + texts[4] + texts[last], special=True))
                got = json.loads(Server.call(dict(messages=talk, max_tokens=1, reasoning_effort=effort))[1])
                self.assertEqual(got['usage']['prompt_tokens'], want, effort)

    def test_while_it_is_read(self):
        """A question whose beginning is still being read by another request waits for that. Nothing is read twice, and the answer is the same."""
        write_model(self.dir / 'long.zdram', positions=8192)
        self.change(model='long.zdram', context=8000)
        text, early = 'Some words that are known before the question. ' * 150, []
        ask = lambda s, **more: Server.json(dict(messages=[dict(role='user', content=s)], max_tokens=8, temperature=0) | more)
        reader = threading.Thread(target=lambda: early.append(ask(text, max_tokens=0, continue_final_message=True)))
        reader.start()
        while reader.is_alive() and not Server.json(None, '/health', 'GET')['sessions']['active']:
            time.sleep(.001)
        got = ask(text + TEXT[0])
        reader.join()
        self.assertGreater(got['usage']['prompt_tokens_details']['cached_tokens'], early[0]['usage']['prompt_tokens'] - 20)
        self.assertEqual(got['choices'], ask(text + TEXT[0], user='calm')['choices'])

    @unittest.skipUnless(sys.platform == 'darwin' and platform.machine() == 'arm64', 'only there the engine chooses how much power it needs')
    def test_calm(self):
        """Somebody waits for an answer, but not for one that says so: that never gets all of the power. The text is the same."""
        write_model(self.dir / 'slow.zdram', positions=8192, idle=20)  # more layers that change no result
        self.addCleanup(self.change, power=Server.get('/engine')['settings']['power'])
        self.change(model='slow.zdram', context=8000, power='auto')

        def ask(then=None, **more):
            """The answer, and what the engine has said about its power meanwhile: is it lower? then: another question, as soon as it is so."""
            body = dict(messages=[dict(role='user', content='Once more: ' * 200)], temperature=2, top_k=1000, top_p=1, seed=7, max_tokens=6000, user=str(time.monotonic())) | more
            got, low, late = [], [], []
            t, second = threading.Thread(target=lambda: got.append(Server.json(body))), threading.Thread(target=lambda: Server.json(body | then))
            t.start()
            while t.is_alive():
                now = Server.get('/engine')
                if now['sessions']['active']:
                    (late if now['sessions']['waiting'] else low).append(now['settings']['cool'])
                if then and True in low[-1:] and not second.ident:
                    second.start()
                time.sleep(.01)
            t.join()
            if second.ident:
                second.join()
            return got[0]['choices'], late if then else low
        text, normal = ask()
        if len(normal) < 12 or True in normal:
            self.skipTest('the computer is too fast, hot, or saves energy')
        same, calm = ask(calm=True)
        self.assertEqual(same, text)
        self.assertTrue(calm[-1])
        if False not in ask()[1]:  # perhaps only because the chip is hot: another mode forgets that
            self.change(power='cool')
            ask(max_tokens=20)
            self.change(power='auto')
            self.assertIn(False, ask()[1])
            self.skipTest('the chip is hot')
        # What is read ahead gets more of it as soon as a question waits for it.
        long = dict(messages=[dict(role='user', content='Once more: ' * 700)], max_tokens=0, calm=True, continue_final_message=True)
        alone, waited = ask(**long)[1], ask(dict(max_tokens=1, calm=False), **long)[1]
        self.assertTrue(alone[-1])
        if len(waited) > 20:
            self.assertIn(False, waited)

    def test_a_question_that_was_waiting(self):
        """All places are taken, and a question waits for one. When its client hangs up, it waits no more: it would get the power that nobody needs, and a place."""
        write_model(self.dir / 'slow.zdram', positions=8192, idle=100)
        self.close()
        self.process = Server.start('--sessions', '1')
        self.change(model='slow.zdram', context=8000)

        def ask(text, **more):
            c = http.client.HTTPConnection('127.0.0.1', Server.port, timeout=60)
            c.request('POST', '/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text)], user=text) | more), {'Content-Type': 'application/json'})
            return c

        def until(**want):  # a pass may take seconds where every step is checked
            end = time.monotonic() + 60
            while True:
                now = Server.get('/health')['sessions']
                if all(now[k] == v for k, v in want.items()) or time.monotonic() > end:
                    return now
                time.sleep(.01)
        long = ask('Once more: ' * 700, max_tokens=0, calm=True, continue_final_message=True)
        self.addCleanup(long.close)
        self.assertEqual(until(active=1)['active'], 1)
        second = ask('And this?', max_tokens=5)
        self.assertEqual(until(waiting=1)['waiting'], 1)
        second.close()
        now = until(waiting=0)
        self.assertEqual((now['active'], now['waiting']), (1, 0))

    def test_same_beginning(self):
        """The first tokens say whether the model shall think. A long chat that goes on in the other way can keep them."""
        frames = (*deepseek('<|im_start|>', '<|im_end|>'), '<|im_end|><|im_end|>')
        text = synthetic.tokenizer(np.random.default_rng(5), modern=True, frames=frames)
        synthetic.compact(self.dir / 'r.zdram', seed=3, kv=1, positions=8192, text=text[0])
        self.assertEqual(self.change(model='r.zdram', context=8000)['model']['thoughts'], 'choice')
        long, talk = 'Some words that are known before the question. ' * 110, lambda s: [dict(role='user', content=s)]
        ask = lambda s, **more: json.loads(Server.call(dict(messages=talk(s), max_tokens=5, temperature=0) | more)[1])
        known = lambda r: r['usage']['prompt_tokens_details']['cached_tokens']
        with zd.Model(self.dir / 'r.zdram') as m:
            ids = {k: m.encode(a + '<｜User｜>' + long + '<｜Assistant｜>' + b, special=True)
                   for k, a, b in (('none', frames[0], '</think>'), ('high', frames[9], '<think>'), ('both', frames[0], '<think>'))}
            words = {k: m.decode(follow(m, v, 0, 0, 5, last=lambda t: 994 <= t < 997 or t > 1001)[len(v):]) for k, v in ids.items()}
        for user in 'ab':
            first = ask(long, user=user, reasoning_effort='none')
            self.assertEqual((first['usage']['prompt_tokens'], known(first)), (len(ids['none']), 0))
            self.assertEqual(first['choices'][0]['message']['content'], words['none'])
            size = json.loads(Server.call(dict(messages=talk(long), user=user, reasoning_effort='high', known=True) | (dict(reread=False) if user == 'a' else {}), '/engine/tokens')[1])
            then = ask(long, user=user, reasoning_effort='high', **(dict(reread=False) if user == 'a' else {}))
            want = 'both' if user == 'a' else 'high'
            self.assertEqual((then['usage']['prompt_tokens'], size['prompt_tokens']), (len(ids[want]),) * 2)
            self.assertEqual(then['choices'][0]['message'].get('reasoning_content', ''), words[want])
            (self.assertGreater if user == 'a' else self.assertLess)(known(then), 4000)
            (self.assertGreater if user == 'a' else self.assertLess)(size['known'], 4000)
        short = ask('hi', user='a', reasoning_effort='none'), ask('hi', user='a', reasoning_effort='high', reread=False)
        self.assertEqual([known(r) for r in short], [0, 0])  # little is read again

    def test_long_thoughts(self):
        """After some tokens of thoughts the answer begins: at the end of a line, later at that of a sentence, and then anywhere."""
        some = [*'abcdefghijklmnopqrstuvwABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789']
        plain, talk = ['x', 'y', *some], [dict(role='user', content='hi')]
        for name, i, new, cases in (('d', 20, '!\n', ((16, 21), (21, 21), (22, 56), (0, 61))), ('e', 40, '5.', ((16, 50), (8, 41))),
                                       ('f', 40, 'k.', ((16, 41), (24, 41), (25, 60), (2, 34)))):
            tokens = plain[:i] + [new] + plain[i + 1:]
            synthetic.harmonic(self.dir / f'{name}.zdram', np.random.default_rng(1), more=tokens[2:])
            self.change(model=f'{name}.zdram')
            for budget, count in cases:
                with self.subTest(new=new, budget=budget):
                    body = dict(messages=talk, temperature=0, reasoning_effort='high', thinking_budget=budget)
                    got = json.loads(Server.call(body)[1])
                    text = got['choices'][0]['message']
                    self.assertEqual((text['reasoning_content'].rstrip('\n'), text['content']), (''.join(tokens[:count]).rstrip('\n'), ''.join(tokens)))
                    self.assertEqual(got['choices'][0]['finish_reason'], 'stop')
                    parts = [json.loads(e[6:]) for e in Server.call(body | dict(stream=True))[1].decode().split('\n\n')[:-2]]
                    self.assertEqual(''.join(p['choices'][0]['delta'].get('content', '') for p in parts), text['content'])

    def test_circles(self):
        """A model that says the same again and again. Its thoughts end soon, as if they had taken long enough, and a text ends a little later, but
        a program may have much more of the same."""
        def circles(t, least, share):
            return any(len({tuple(t[i:i + 12]) for i in range(len(t) - w, len(t) - 11)}) * share <= w
                       for w in ((least * 181 // 128 if k % 2 else least) << k // 2 for k in range(9)) if w <= len(t) and len(t) % (w // 8) == 0)

        some, talk = [*'abcdefghijklmnopqrstuvwABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'], [dict(role='user', content='hi')]
        ends = set()
        for i, more in enumerate(([*some[:20], '!\n'], [*some[:20], '.'], some[:30], some[:57])):
            synthetic.harmonic(self.dir / f'd{i}.zdram', np.random.default_rng(1), more=more, round='thoughts')
            self.change(model=f'd{i}.zdram', context=8192)
            for budget in 0, 30, 5000:
                t, most = [], budget
                for x in itertools.cycle(['x', 'y', *more, '\n\n']):  # the last one begins a message, a part of the thoughts
                    t.append(x)
                    if (not most or len(t) < most) and circles(t, 200, 3):
                        most = len(t)
                    late, text = len(t) - most, ''.join(t)
                    full = text[-1:] == '.' and not text[-2:-1].isdigit()
                    if most and late >= 0 and (text[-1:] == '\n' or full and late >= most // 16 + 16 or late >= most // 8 + 32):
                        break
                got = json.loads(Server.call(dict(messages=talk, temperature=0, reasoning_effort='high', thinking_budget=budget, max_tokens=7000))[1])
                with self.subTest(more=len(more), budget=budget):
                    self.assertEqual(got['choices'][0]['message']['reasoning_content'].rstrip('\n'), text.rstrip('\n'))
                    ends.add(len(t))
        self.assertGreater(len(ends), 6)
        for i, more in enumerate((some[:20], some[:57], ['```', *some[:13]], ['```', *some[:40]])):
            synthetic.harmonic(self.dir / f'e{i}.zdram', np.random.default_rng(1), more=more, round='text')
            self.change(model=f'e{i}.zdram', context=8192)
            t = []
            for x in itertools.cycle(['y', *more, 'x']):
                t.append(x)
                if circles(t, 400, 8) and (t.count('```') % 2 == 0 or circles(t, 4096, 16)):
                    break
            got = json.loads(Server.call(dict(prompt='x', temperature=0, max_tokens=7000), '/v1/completions')[1])
            with self.subTest(more=len(more)):
                self.assertEqual((got['choices'][0]['text'], got['choices'][0]['finish_reason'], got['usage']['completion_tokens']), (''.join(t), 'length', len(t)))
                self.assertIs(got['zerodram']['round'], True)
        got = json.loads(Server.call(dict(prompt='x', temperature=0, max_tokens=300), '/v1/completions')[1])
        self.assertNotIn('round', got['zerodram'])

    def test_hasten(self):
        """Somebody does not want to wait for the end of the thoughts: they end at once, and the answer follows."""
        synthetic.harmonic(self.dir / 'd.zdram', np.random.default_rng(1), more=[f'w{i}' for i in range(600)], round='thoughts')
        self.change(model='a.zdram')
        self.change(model='d.zdram', context=8192)
        body = dict(messages=[dict(role='user', content='hi')], temperature=0, reasoning_effort='high', max_tokens=7000, stream=True, stream_options=dict(include_usage=True))

        def thoughts(hasten, **more):
            c, got, name = http.client.HTTPConnection('127.0.0.1', Server.port, timeout=60), [], None
            c.request('POST', '/v1/chat/completions', json.dumps(body | more), {'Content-Type': 'application/json'})
            for line in c.getresponse():
                if line.startswith(b'data: {'):
                    got.append(json.loads(line[6:]))
                    if hasten and not name and got[-1]['choices'][0]['delta'].get('reasoning_content'):
                        name = got[-1]['id']
                        self.assertEqual(Server.call(dict(id=name), '/engine/hasten'), (200, b'{}'))
            c.close()
            text = ''.join(p['choices'][0]['delta'].get('reasoning_content', '') for p in got if p['choices'])
            said = ''.join(p['choices'][0]['delta'].get('content', '') for p in got if p['choices'])
            self.assertTrue(said.startswith('xy') and text.startswith('xy'), (text[:40], said[:40]))
            return text.count('w'), name
        long, short = thoughts(False)[0], [thoughts(True) for _ in range(5)]
        self.assertGreater(long, 2000)  # until it is noticed that they go round
        self.assertLess(min(n for n, _ in short), long / 4)
        self.assertEqual(thoughts(True, calm=True)[0], long)  # nobody has waited for this one. It gets more power, but keeps its thoughts
        for b, want in (dict(id=short[0][1]), 404), (dict(id='x'), 404), (dict(id=5), 400), ({}, 400):  # it is over, or was never there
            self.assertEqual(Server.call(b, '/engine/hasten')[0], want)
        self.assertEqual(Server.call(None, '/engine/hasten', 'GET')[0], 405)

    def test_emojis(self):
        """A model that wants to write one: the best other token follows, unless the user has written this emoji."""
        smile, talk = '\U0001F600', [dict(role='user', content='hi')]
        number = synthetic.harmonic(self.dir / 'd.zdram', np.random.default_rng(1), more=[smile])
        self.change(model='d.zdram')

        def answer(messages=talk, **k):
            return json.loads(Server.call(dict(messages=messages, max_tokens=12) | k)[1])['choices'][0]['message']['content']
        for k in ({}, dict(emoji=True)):
            self.assertEqual(answer(temperature=0, **k), 'xy' + smile)
        with zd.Model(self.dir / 'd.zdram') as m, m.session(300) as s:
            h = s.append(m.chat(talk).tolist() + [number['x'], number['y']])
            best = [t for t in m.select(h, 9, True)[0][0].tolist() if smile not in m.decode([t])][0]
            want = 'xy' + m.decode([best] * 10)
        self.assertNotIn(smile, want)
        self.assertEqual(answer(temperature=0, emoji=False), want)
        for seed in range(20):
            self.assertNotIn(smile, answer(temperature=1.5, seed=seed, emoji=False))
        self.assertEqual(answer([dict(role='user', content='what is \u2705 and ' + smile + '?')], temperature=0, emoji=False), 'xy' + smile)
        self.assertNotIn(smile, answer([dict(role='user', content='what is \u2705?')], temperature=0, emoji=False))
        self.assertNotIn(smile, answer([*talk, dict(role='assistant', content=smile), *talk], temperature=0, emoji=False))

    def test_letters(self):
        """Letters of a script that the conversation does not have come only if the model is sure of them."""
        han, talk = [chr(0x4e00 + 37 * i) for i in range(200)], [dict(role='user', content='hi')]
        synthetic.harmonic(self.dir / 'g.zdram', np.random.default_rng(1), more=[*'abc', *han])
        self.change(model='g.zdram')

        def answer(messages=talk, count=5, **k):
            return json.loads(Server.call(dict(messages=messages, max_tokens=count) | k)[1])['choices'][0]['message']['content']

        def some(**k):  # after a c the model is sure of the first one
            return sum(any(c in han for c in answer(temperature=2, top_k=1000, top_p=1, seed=seed, **k).split('c')[0]) for seed in range(60))
        self.assertGreater(some(), 4)
        self.assertEqual(some(foreign=False), 0)
        self.assertGreater(some(foreign=False, messages=[dict(role='user', content=f'what is {han[7]}?')]), 4)
        self.assertEqual(some(foreign=False, messages=[*talk, dict(role='assistant', content=han[7]), *talk]), 0)
        for k in (dict(temperature=0), dict(temperature=.5, seed=1)):  # it is sure
            self.assertEqual(answer(count=9, foreign=False, **k), 'xyabc' + ''.join(han[:4]))

    @unittest.skipUnless(shutil.which(os.environ.get('CXX', 'c++')), 'a compiler is missing')
    def test_where_letters_belong(self):
        """How sure it has to be: half is enough at the beginning of a line, behind a bracket, a colon or a dash, but not in the middle of a sentence. What has
        begun may go on."""
        half = ('il sushi', ' (寿'), ('il sushi (', '寿'), ('in russo: ', 'Лев'), ("dice '", '即'), ('', '即'), ('Uno\n', '即'), ('- ', '寿'), ('**', '寿'), ('casa – ', '家'), ('| ', '寿司'), \
            ('a = "', '你'), ('x\n1. ', '寿'), ('x\n  12) ', '寿'), ('1. **', '寿')
        nearly = ('Cuoci la pasta e', ' 即'), ('Cuoci la pasta e ', '即'), ("dell'", '即'), ('**pasta** ', '即'), ('è pronta. ', '即'), ('ci sono 5 ', '斤'), ('perché', '即'), ('nel 12. ', '即'), ('x\n12 ', '即'), \
            ('Questo testo ha più di quaranta caratteri, davvero', ' 即'), ('la « ', '即')
        begun = ('il sushi (寿', '司'), ('(寿司), ', '天'), ('in russo: Лев', ' Николай')
        (self.dir / 'letters.cpp').write_text('''#include "plain.hpp"
            #include <iostream>
            int main() {
                zd::Plain p;
                p.allow("ciao");
                for (std::string before, next; std::getline(std::cin, before, '|') && std::getline(std::cin, next, '|');) std::cout << p.needs(before, next) << ' ' << p.strange(next) << '\\n';
            }''')
        subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++20', '-I', Path(__file__).resolve().parents[1] / 'src', self.dir / 'letters.cpp', '-o', self.dir / 'letters'], check=True)
        for cases, wanted in (half, '0.5 1'), (nearly, '0.97 1'), (begun, '0 1'):
            text = ''.join(x.replace('|', '=') + '|' for case in cases for x in case)
            out = subprocess.run([self.dir / 'letters'], input=text.encode(), capture_output=True, check=True).stdout.decode().splitlines()
            self.assertEqual(list(zip(cases, out)), [(case, wanted) for case in cases])

    def test_steady(self):
        """Inside of words and numbers only what the model is sure of. Between them it is as free as before."""
        words, talk = [' ' + a + b for a in 'bdfgl' for b in 'aeiou'], [dict(role='user', content='hi')]
        synthetic.harmonic(self.dir / 's.zdram', np.random.default_rng(1), more=['a', '\u00e8', 'b', *words[:3], '1', '9', '4', '-', *words[3:]])
        self.change(model='s.zdram')

        def answers(past, **k):
            talked = [*talk, dict(role='assistant', content=past)]
            return [json.loads(Server.call(dict(messages=talked, continue_final_message=True, max_tokens=5, temperature=2, top_k=1000, top_p=1, seed=seed) | k)[1])['choices'][0]['message']['content'] for seed in range(30)]
        self.assertGreater(len({x[:4] for x in answers('x')}), 3)
        out = answers('x', steady=1)
        self.assertEqual({x[:4] for x in out}, {'ya\u00e8b'})
        self.assertGreater(len({x[4:] for x in out}), 3)  # the word may end in many ways
        self.assertGreater(len({x[:3] for x in answers(words[2])}), 3)
        self.assertEqual({x[:3] for x in answers(words[2], steady=1)}, {'194'})  # a number begins here
        self.assertGreater(len({x[:1] for x in answers('-', steady=1)}), 3)  # and here none
        self.assertEqual((answers('x', steady=.999), answers('x', steady=0)), (out, answers('x')))
        for bad in 2, -1, 'x':
            self.assertEqual(Server.call(dict(messages=talk, steady=bad))[0], 400)

    def test_block_temperature(self):
        """Inside of code blocks of one kind there is less chance, and nowhere else. The text is as if somebody had changed the temperature at the end of every line that begins
        or ends such a block, whatever the engine has guessed."""
        talk, drawn, other = [dict(role='user', content='hi')], [0, 0], 0
        number = synthetic.harmonic(self.dir / 't.zdram', np.random.default_rng(1), more=[' ', '\n', '```', 'run', '`', *'abcdefg', '\n```', 'sh', '\n  ````\n', '\n```run\n', *'hijk', '```\n'], round='text')
        words = {i for x, i in number.items() if not x.startswith('<|')}  # every other token ends the answer
        self.change(model='t.zdram')

        def inside(text):
            marks, name = 0, ''
            for line in text.split('\n')[:-1]:
                found = re.fullmatch(r' *(`{3,}) *([^ `]*)([^`]*)', line)
                if found and not marks:
                    marks, name = len(found[1]), found[2]
                elif found and len(found[1]) >= marks and not (found[2] + found[3]).strip():
                    marks = 0
            return marks > 0 and name == 'run'

        def expected(m, past, seed, calm):
            ids = np.concatenate([m.chat(talk), m.encode(past)]).tolist()
            first = len(ids)
            with m.session(first + 128) as s:
                h = s.append(ids)
                while len(ids) < first + 120:
                    calmer = calm and inside(past + m.decode(ids[first:]))
                    drawn[bool(calmer)] += 1
                    ids.append(pick(m, h, len(ids), min(1.1, calm) if calmer else 1.1, seed, 1000, 1))
                    if ids[-1] not in words:
                        return m.decode(ids[first:-1])
                    h = s.append(ids[-1:])
            return m.decode(ids[first:])
        with zd.Model(self.dir / 't.zdram') as m:
            for past in 'x', '```run\na', '```run', '```sh\na', '````run\n```\n', '```run\na\n```\n', 'x ```run\na', '  ```  run python\n':
                for seed in range(12):
                    for calm in .05, 1.9:
                        got = json.loads(Server.call(dict(messages=[*talk, dict(role='assistant', content=past)], continue_final_message=True, max_tokens=120, temperature=1.1, top_k=1000, top_p=1, seed=seed,
                                                          block_temperature={'run': calm, 'other': .1}))[1])['choices'][0]['message']['content']
                        with self.subTest(past=past, seed=seed, calm=calm):
                            self.assertEqual(got, expected(m, past, seed, calm))
                            other += got != expected(m, past, seed, None)
                            if calm > 1.1:
                                self.assertEqual(got, expected(m, past, seed, None))
        self.assertGreater(min(drawn), 500)
        self.assertGreater(other, 20)
        for bad in 2, [1], {'run': 3}, {'run': 'x'}, {str(i): 1 for i in range(17)}:
            self.assertEqual(Server.call(dict(messages=talk, max_tokens=1, block_temperature=bad))[0], 400)

    def test_avoided_words(self):
        """Words of another language come only if the model is nearly certain, but in programs, names, quotations and titles they are free."""
        words, talk = [a + b + c for a in 'bdfgl' for b in 'aeiou' for c in 'mnrst'], [dict(role='user', content='hi')]
        synthetic.harmonic(self.dir / 'w.zdram', np.random.default_rng(1), more=[*'abc', *(' ' + w for w in words)])
        self.change(model='w.zdram')

        def answer(past='', count=5, **k):
            more = dict(messages=[*talk, dict(role='assistant', content=past)], continue_final_message=True) if past else dict(messages=talk)
            return json.loads(Server.call(dict(max_tokens=count, avoid=words) | more | k)[1])['choices'][0]['message']['content']

        def some(*past, **k):  # after a c the model is certain of the first one
            out = [answer(*past, temperature=2, top_k=1000, top_p=1, seed=seed, **k).split('c')[0] for seed in range(40)]
            return sum(any(' ' + w in x for w in words) for x in out)
        self.assertGreater(some(avoid=[]), 4)
        self.assertGreater(some(avoid=words[:100]), 1)
        self.assertEqual(some(), 0)
        for past in 'He said "this" and', '**x** (y) and', 'x\n```\ny\n```\nand', '* one of', 'and `x` or':
            self.assertEqual(some(past), 0, past)
        for past in 'He said "this', 'x **y', 'x *y', '\n```run\nx', 'x `y', 'x (y', 'x \u00ab y', f'x {words[3]} y {words[5]}, {words[9]} z':
            self.assertGreater(some(past), 1, past)
        for k in dict(temperature=0), dict(temperature=.5, seed=1):  # it is certain
            self.assertEqual(answer(count=6, **k), 'xyabc ' + words[0])
        for bad in 'the', [1], [''], ['x' * 65], ['x'] * 5001:
            self.assertEqual(Server.call(dict(messages=talk, avoid=bad))[0], 400)
        # A sentence may begin with a name: with a capital letter only those are held back that are in the list like this.
        names = [w.capitalize() for w in words]
        synthetic.harmonic(self.dir / 'n.zdram', np.random.default_rng(1), more=[*'abc', *(' ' + w for w in names)])
        self.change(model='n.zdram')

        def named(past, avoid, first=True):
            out = [answer(past, temperature=2, top_k=1000, top_p=1, seed=seed, avoid=avoid).split('c')[0] for seed in range(40)]
            return sum(any((x.find(' ' + w) == 0) if first else ' ' + w in x for w in names) for x in out)
        for past in 'He said this.', 'x!', '1.':
            self.assertGreater(named(past, words, False), 1, past)
            self.assertEqual(named(past, names), 0, past)
        self.assertGreater(sum(named(past, names, False) for past in ('He said', 'x y and', 'one of')), 2)  # and in the middle of a sentence it is one

    def test_experts(self):
        about = self.change(model='c.zdram')['model']
        for _ in range(100):
            seen = Server.call(None, '/engine/experts', 'GET')[1]
            if all(x & 128 for x in seen):
                break
            time.sleep(.05)
        self.assertEqual(len(seen), about['layers'] * about['experts'])
        self.assertTrue(all(x == 128 for x in seen))
        self.answer()
        used = sum((x & 127) > 0 for x in Server.call(None, '/engine/experts', 'GET')[1])
        self.assertGreater(used, about['layers'])
        work = Server.get('/engine')['work']
        self.assertGreater(work['experts'], 0)
        # With little memory only some of them fit.
        about = self.change(memory=10**6)
        self.assertEqual(json.loads(self.answer()[1])['choices'][0]['message']['content'], self.want['c'])
        seen = Server.call(None, '/engine/experts', 'GET')[1]
        self.assertTrue(0 < sum(x >> 7 for x in seen) < len(seen))
        # A conversation about code has other experts in memory, and the same answers.
        self.assertEqual(Server.call(dict(mode='code'), '/engine/mode'), (200, b'{}'))
        self.assertEqual(Server.call(None, '/engine/mode', 'GET')[0], 405)
        for bad in dict(mode='fast'), dict(mode=1), {}:
            self.assertEqual(Server.call(bad, '/engine/mode')[0], 400)
        self.assertEqual(Server.call(Server.ask(TEXT[0], mode='fast'))[0], 400)
        self.assertEqual(json.loads(self.answer(mode='code')[1])['choices'][0]['message']['content'], self.want['c'])
        self.assertEqual(json.loads(self.answer(mode='chat')[1])['choices'][0]['message']['content'], self.want['c'])

    def test_during_answers(self):
        """An exchange ends the answers of the old model, and nobody gets a mixture."""
        self.change(model='a.zdram')
        out, stop = [], threading.Event()
        self.addCleanup(stop.set)

        def ask():
            while not stop.is_set():
                status, content = self.answer()
                out.append((status, json.loads(content)))

        def good():
            return {x['choices'][0]['message']['content'] for status, x in out[:] if status == 200}

        threads = [threading.Thread(target=ask) for _ in range(6)]
        for t in threads:
            t.start()
        refused = 0
        for i in range(12):
            status, _ = Server.call(dict(model='ab'[i % 2 ^ 1] + '.zdram'), '/engine')
            self.assertIn(status, (200, 409))
            refused += status == 409
            time.sleep(.03)
        for name in 'ab':  # a slow computer may not have finished any answer of one of them
            self.change(model=name + '.zdram')
            end = time.monotonic() + 40
            while self.want[name] not in good() and time.monotonic() < end:
                time.sleep(.05)
        stop.set()
        for t in threads:
            t.join()
        self.assertEqual(good(), {self.want['a'], self.want['b']})
        self.assertTrue(all(status in (200, 503) for status, _ in out))
        self.assertEqual(refused, 0)


class Key(unittest.TestCase):
    def test_key(self):
        with tempfile.TemporaryDirectory() as d:
            Server.model = write_model(d + '/m.zdram')
            process = Server.start(env=dict(ZERODRAM_KEY='secret'))
            try:
                body = Server.ask('Hi', max_tokens=4)
                for head, status in (({}, 401), ('secreT', 401), ('secret', 200)):
                    head = {'Authorization': 'Bearer ' + head} if head else {}
                    self.assertEqual(Server.call(body, head=head)[0], status)
                self.assertEqual(Server.call(None, '/health', 'GET')[0], 401)
            finally:
                process.terminate()
                process.communicate(timeout=20)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Python(unittest.TestCase):
    """Pyodide, for programs in Python: it comes from its place only as it is there, and stays. ZERODRAM_PYODIDE: a folder with its real
    files, for the whole way."""

    def test_python(self):
        real = os.environ.get('ZERODRAM_PYODIDE')
        with tempfile.TemporaryDirectory() as d:
            source, kept = Path(d, 'from'), Path(d, '.python-314.0.8')
            source.mkdir()
            (source / 'pyodide.mjs').write_bytes(b'x' * 17758)  # as large as the real one, but another file
            if real:
                shutil.copy(Path(real, 'pyodide-lock.json'), source)
            web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(source)))
            threading.Thread(target=web.serve_forever, daemon=True).start()
            self.addCleanup(web.server_close)
            self.addCleanup(web.shutdown)
            Server.model = write_model(d + '/m.zdram')
            process = Server.start(env=dict(ZERODRAM_PYTHON=f'http://127.0.0.1:{web.server_port}/'))
            try:
                status, body = Server.call(None, '/python/pyodide.mjs', 'GET')
                self.assertEqual(status, 503)
                self.assertIn(b'has not arrived as it is', body)
                self.assertFalse((kept / 'pyodide.mjs').exists())
                self.assertEqual(Server.call(None, '/python/pyodide.asm.wasm', 'GET')[0], 503)  # it is not there at all
                self.assertEqual(Server.call(None, '/python/other.js', 'GET')[0], 404)
                if real:
                    want = Path(real, 'pyodide-lock.json').read_bytes()
                    self.assertEqual(Server.call(None, '/python/pyodide-lock.json', 'GET'), (200, want))
                    self.assertEqual((kept / 'pyodide-lock.json').read_bytes(), want)
                    (source / 'pyodide-lock.json').unlink()
                    self.assertEqual(Server.call(None, '/python/pyodide-lock.json', 'GET'), (200, want))  # from the folder now
            finally:
                process.terminate()
                process.communicate(timeout=20)


if __name__ == '__main__':
    unittest.main()
