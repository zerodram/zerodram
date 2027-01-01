"""Long texts that have been read stay on the disk. The answers after them are the same in another conversation and in another
program, and what a conversation has left there goes with it."""
import contextlib
import json
import random
import socket
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import hybrids
import synthetic
import test_server
import zerodram as zd
from test_deep import text
from test_program import write_model

LINE, LEAST = 'Tell me more. ', 2048


class Shelf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        at = Path(cls.folder.name)
        write_model(at / 'compact.zdram', positions=4096)
        synthetic.large(at / 'large.zdram', seed=3, positions=4096, calm=True, text=synthetic.tokenizer(np.random.default_rng(3))[0])
        synthetic.deep(at / 'deep.zdram', seed=4, positions=4096, text=text(4))
        hybrids.hybrid(at / 'hybrid.zdram', seed=6, positions=4096, text=text(6))
        hybrids.hybrid(at / 'long.zdram', seed=7, positions=32768, text=text(7))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    @contextlib.contextmanager
    def server(self, kind, cache, *options):
        """Asks for the continuation of a text: the answer, and how much of the text did not have to be read."""
        class Server(test_server.Server):
            model = str(Path(self.folder.name) / f'{kind}.zdram')
        process = Server.start('--no-neural', '--readings', '200', *options, env=dict(ZERODRAM_CACHE=str(cache)))

        def ask(prompt, **k):
            r = Server.json(dict(prompt=prompt, max_tokens=12, temperature=0) | k, '/v1/completions')
            return r['choices'][0]['text'], r['usage']['prompt_tokens_details']['cached_tokens']
        ask.server = Server
        try:
            yield ask
        finally:
            process.terminate()
            log = process.communicate(timeout=20)[1].decode()
            self.assertEqual(process.returncode, 0, log[-4000:])

    @contextlib.contextmanager
    def begun(self, ask, **k):
        """An answer of which the first words are there."""
        body = json.dumps(dict(max_tokens=300, temperature=1, seed=3, stream=True) | k).encode()
        with socket.create_connection(('127.0.0.1', ask.server.port)) as s:
            s.sendall(b'POST /v1/completions HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
            got = b''
            while got.count(b'data: ') < 5: got += s.recv(4096)
            yield s

    def long(self, kind, count=2600):
        with zd.Model(Path(self.folder.name) / f'{kind}.zdram', 1) as m:
            return LINE * (count // len(m.encode(LINE)))

    def test_same_answers(self):
        for kind in 'compact', 'large', 'deep', 'hybrid':
            begin, ends = self.long(kind), ('?', '!', 'Tell me why.')
            with tempfile.TemporaryDirectory() as cache, zd.Model(Path(self.folder.name) / f'{kind}.zdram', 1, 0, 1) as m:
                least = str(m.stats()['least'] // 1_000_000 + 1)
                with self.server(kind, cache, '--readings', '0') as ask:
                    want = [ask(begin + e)[0] for e in ends]
                self.assertEqual(list(Path(cache).iterdir()), [])
                for options in (), ('--memory', least):
                    with self.subTest(kind=kind, options=options):
                        with self.server(kind, cache, *options) as ask:
                            text, cached = ask(begin + ends[0])
                            self.assertEqual(text, want[0])
                            self.assertEqual(cached >= LEAST, options != ())  # from the program before
                        self.assertEqual(len(list(Path(cache).iterdir())), 1)
                        with self.server(kind, cache, *options) as ask:
                            for e, w in list(zip(ends, want))[1:]:
                                text, cached = ask(begin + e)
                                self.assertEqual(text, w)
                                self.assertGreaterEqual(cached, LEAST)

    def test_files_of_their_own(self):
        """A long conversation has its records in a file already. The next programs go on from there, and nothing is written twice."""
        parts = [self.long('long', n) for n in (9000, 3000, 3000)]
        texts = [''.join(parts[:n]) + '?' for n in (1, 2, 3)]
        with tempfile.TemporaryDirectory() as cache, zd.Model(Path(self.folder.name) / 'long.zdram', 1, 0, 1) as m:
            names = lambda end: sorted(p.name for p in Path(cache).iterdir() if p.name.endswith(end))
            size = lambda: sum(p.stat().st_size for p in Path(cache).iterdir())
            memory = '--memory', str(m.stats()['least'] // 1_000_000 + 40)
            with self.server('long', cache, '--readings', '0') as ask:
                want = [ask(t)[0] for t in texts]
            with self.server('long', cache, *memory) as ask:
                self.assertEqual(ask(texts[0]), (want[0], 0))
            whole = size()
            self.assertEqual((len(names('.read')), len(names('.past'))), (1, 1))
            for limit in memory, memory, ('--memory', str(m.stats()['least'] // 1_000_000 + 400)):
                with self.subTest(limit=limit), self.server('long', cache, *limit) as ask:
                    for t, w in zip(texts, want):
                        text, cached = ask(t)
                        self.assertEqual(text, w)
                        self.assertGreaterEqual(cached, 8000)
            # Each text is a third longer than the one before, so all three stay, but what they have in common is there once.
            self.assertEqual(len(names('.read')), 3)
            self.assertLess(size(), 2.2 * whole)
            with self.server('long', cache, *memory) as ask:
                self.assertGreater(ask(texts[2], store=False)[1], 8000)
                self.assertEqual(ask.server.get('/engine')['readings'], size())
                ask.server.json(dict(all=True), '/engine/readings')
                self.assertEqual((names('.read'), ask.server.get('/engine')['readings']), ([], 0))
                self.assertEqual(ask(texts[2], store=False)[0], want[2])
            self.assertEqual(list(Path(cache).iterdir()), [])

    def test_file_is_gone(self):
        """Records in a file that is damaged or gone: the text is read again. A program that was killed leaves nothing for ever."""
        begin = self.long('long', 9000)
        with tempfile.TemporaryDirectory() as cache, zd.Model(Path(self.folder.name) / 'long.zdram', 1, 0, 1) as m:
            memory = '--memory', str(m.stats()['least'] // 1_000_000 + 40)
            file = lambda end: next(p for p in Path(cache).iterdir() if p.name.endswith(end))
            with self.server('long', cache, *memory) as ask:
                want = ask(begin + '?')[0]
            read, past = file('.read').read_bytes(), file('.past').read_bytes()
            for how in 'gone', 'short', 'damaged':
                with self.subTest(how=how):
                    now = file('.past')
                    if how == 'gone':
                        now.unlink()
                    else:
                        bad = bytearray(now.read_bytes())
                        bad = bad[:len(bad) // 2] if how == 'short' else bytes(b ^ 1 for b in bad)
                        now.write_bytes(bad)
                    with self.server('long', cache, *memory) as ask:
                        self.assertEqual(ask(begin + '?'), (want, 0))  # and it stays there again
                    with self.server('long', cache, *memory) as ask:
                        text, cached = ask(begin + '!')
                        self.assertGreater(cached, 8000)
                        self.assertEqual(len(list(Path(cache).iterdir())), 2)
            (Path(cache) / ('0' * 32 + '.past')).write_bytes(past)
            (Path(cache) / 'x.read').write_bytes(read[:1000])
            with self.server('long', cache, *memory) as ask:
                self.assertGreater(ask(begin + '.', store=False)[1], 8000)
            self.assertEqual(len(list(Path(cache).iterdir())), 2)

    def test_whose(self):
        """Another user cannot notice what is there, and a conversation takes what it has left with it."""
        begin = self.long('compact')
        with tempfile.TemporaryDirectory() as cache:
            files = lambda: len(list(Path(cache).iterdir()))
            with self.server('compact', cache) as ask:
                ask(begin + '?', user='one', store=False)
            self.assertEqual(files(), 0)
            with self.server('compact', cache) as ask:
                ask('More. ' + begin + '?', user='one')
                ask('Less. ' + begin + '?', user='two')
            self.assertEqual(files(), 2)
            with self.server('compact', cache) as ask:
                self.assertEqual(ask('More. ' + begin + '!', user='two', store=False)[1], 0)
                self.assertGreaterEqual(ask('More. ' + begin + '!', user='one')[1], LEAST)
                self.assertGreater(ask.server.get('/engine')['readings'], 0)
                for what, left in ((dict(user='three'), 2), (dict(user='one'), 1), (dict(all=True), 0)):
                    ask.server.json(what, '/engine/readings')
                    self.assertEqual(files(), left)
                self.assertEqual(ask.server.call({}, '/engine/readings')[0], 400)
                self.assertGreaterEqual(ask('Less. ' + begin + '.', user='two', store=False)[1], 0)  # the file is gone

    def test_beginnings(self):
        """A short text that many requests begin with stays, too, if one says so. It belongs to no conversation, and the answers after it are the same."""
        for kind in 'compact', 'large', 'deep', 'hybrid':
            with self.subTest(kind), tempfile.TemporaryDirectory() as cache:
                begin, always = self.long(kind, 300) + '\n\n', dict(max_tokens=0, store='always')

                def files(ask):
                    ask('Hi.', store=False)  # then the file of the request before is finished
                    return sorted(p.name for p in Path(cache).iterdir())
                with self.server(kind, cache, '--readings', '0') as ask:
                    want = [ask(begin + e)[0] for e in ('Why?', 'Go on.')]
                    ask(begin, **always)
                    self.assertEqual(files(ask), [])
                with self.server(kind, cache) as ask:
                    ask(begin, max_tokens=0)
                    self.assertEqual(files(ask), [])  # nobody has said so
                    ask(begin, **always)  # it is in the memory already
                    one = files(ask)
                    self.assertEqual([Path(name).suffix for name in one], ['.read'])
                    ask(begin, **always)
                    ask('Hi.', **always)  # too short
                    self.assertEqual(files(ask), one)
                with self.server(kind, cache) as ask:
                    whole = ask.server.json(dict(prompt=begin, **always), '/v1/completions')['usage']
                    least = whole['prompt_tokens'] - 33  # a state is there for every 32nd token, and the last one is computed
                    self.assertGreaterEqual(whole['prompt_tokens_details']['cached_tokens'], least)
                    self.assertEqual(files(ask), one)
                    for text, w in zip(('Why?', 'Go on.'), want):
                        for who in 'one', 'two':
                            got, cached = ask(begin + text, user=who, store=False)
                            self.assertEqual(got, w)
                            self.assertGreaterEqual(cached, least)
                    ask.server.json(dict(user='one'), '/engine/readings')
                    self.assertEqual(files(ask), one)
                    ask.server.json(dict(all=True), '/engine/readings')
                    self.assertEqual(files(ask), [])

    def test_a_deleted_chat_leaves_nothing(self):
        """Chats go on from a beginning that stays. Their records are in files of their own, which go with them, and the beginning is still known."""
        begin, texts = self.long('long', 1250) + '\n\n', [self.long('long', 9000) + '?', 'Other. ' + self.long('long', 9000) + '?']
        with tempfile.TemporaryDirectory() as cache, zd.Model(Path(self.folder.name) / 'long.zdram', 1, 0, 1) as m:
            options = '--memory', str(m.stats()['least'] // 1_000_000 + 40), '--tied'  # as the app starts it: all chats are those of one person

            def size(ask):
                ask('Hi.', store=False)  # then the file of the request before is finished
                return sum(p.stat().st_size for p in Path(cache).iterdir())
            with self.server('long', cache, *options) as ask:
                ask(begin, max_tokens=0, store='always')
                alone = size(ask)
                for i, text in enumerate(texts):
                    ask(begin + text, user=f'chat {i}')
                self.assertGreater(size(ask), 5 * alone)
                for i in range(len(texts)):
                    ask.server.json(dict(user=f'chat {i}'), '/engine/readings')
                self.assertEqual(size(ask), alone)
            with self.server('long', cache, *options) as ask:
                self.assertGreater(ask(begin + 'Why?', store=False)[1], 1000)

    def test_a_chat_deleted_while_it_is_answered(self):
        """Nothing of it comes to the disk afterwards, neither if the answer is ended first, as the page does it, nor if it goes on."""
        text = self.long('compact', 2600) + '?'
        with tempfile.TemporaryDirectory() as cache, self.server('compact', cache, '--tied') as ask:
            for ends in True, False:
                with self.begun(ask, prompt=text, user='chat') as s:
                    if ends: s.close()
                    ask.server.json(dict(user='chat'), '/engine/readings')
                    while not ends and s.recv(4096): pass
                ask('Hi.', store=False)  # then what came before is finished
                self.assertEqual([p.name for p in Path(cache).iterdir()], [], ends)
            ask(text, user='chat')  # the next answer in a chat with this name stays
            ask('Hi.', store=False)
            self.assertEqual(len(list(Path(cache).iterdir())), 1)

    def test_a_stopped_answer(self):
        """Who stops an answer about a long text, or closes the program while it is written, does not wait for the text again the next day."""
        for kind in 'large', 'hybrid':
            with self.subTest(kind), tempfile.TemporaryDirectory() as cache:
                text = self.long(kind)
                with self.server(kind, cache) as ask:
                    with self.begun(ask, prompt=text + 'Why?', user='chat'): pass
                    ask('Hi.', store=False)
                with self.server(kind, cache) as ask:
                    self.assertGreaterEqual(ask(text + 'And now?', user='chat')[1], LEAST)

    def test_what_another_chat_needs_is_kept_again(self):
        """Two chats begin with the same long text. When the first one is deleted, the second one still has all of it the next day."""
        for kind in 'large', 'hybrid', 'long':
            with self.subTest(kind), tempfile.TemporaryDirectory() as cache, zd.Model(Path(self.folder.name) / f'{kind}.zdram', 1, 0, 1) as m:
                options = '--memory', str(m.stats()['least'] // 1_000_000 + 60), '--tied'
                text = self.long(kind, 400) + '\n\n' + self.long(kind, 2700) + 'What is it?'
                with self.server(kind, cache, *options) as ask:
                    ask(self.long(kind, 400) + '\n\n', max_tokens=0, store='always')
                    ask(text[:-11] + 'Why?', user='first')
                    text += ask(text, user='second')[0] + '\n' + self.long(kind, 100)
                    ask.server.json(dict(user='first'), '/engine/readings')
                    ask(text + 'And now?', user='second')
                with self.server(kind, cache, *options, '--readings', '0') as ask:
                    want = ask(text + 'Really?')[0]
                with self.server(kind, cache, *options) as ask:
                    answer, known = ask(text + 'Really?', user='second')
                    self.assertEqual(answer, want)
                    self.assertGreater(known, LEAST)

    def test_ordinary_chats_are_not_kept(self):
        """A long text that was read at once is, and not a chat of many short messages, even if it begins with the same words."""
        for kind in 'compact', 'large':
            with self.subTest(kind), tempfile.TemporaryDirectory() as cache, self.server(kind, cache, '--tied') as ask:
                ask(self.long(kind) + 'Why?', user='long')
                chat = LINE
                for _ in range(20):
                    chat += self.long(kind, 110) + '\n'
                    chat += ask(chat, user='chat')[0] + '\n'
                ask('Hi.', store=False)
                self.assertEqual(len([p for p in Path(cache).iterdir() if p.name.endswith('.read')]), 1)

    def test_empty_while_something_is_read(self):
        """Nothing that began before all readings were deleted comes back, and what is read afterwards stays."""
        for kind in 'large', 'hybrid':
            with self.subTest(kind), tempfile.TemporaryDirectory() as cache, self.server(kind, cache, '--tied') as ask, ThreadPoolExecutor(1) as pool:
                for i, wait in enumerate((.01, .03, .06, .1, .15, .2, .3)):
                    reads = pool.submit(ask, f'{i}. ' + self.long(kind, 1500), max_tokens=0, store='always')
                    while not reads.done() and not any(ask.server.get('/health')['sessions'][k] for k in ('active', 'waiting')): pass  # until it has begun
                    time.sleep(wait)
                    ask.server.json(dict(all=True), '/engine/readings')
                    reads.result()
                    ask('Hi.', store=False)
                    self.assertEqual([p.name for p in Path(cache).iterdir()], [], wait)
                ask(self.long(kind, 1500), max_tokens=0, store='always')
                ask('Hi.', store=False)
                self.assertGreater(len(list(Path(cache).iterdir())), 0)

    def test_several_at_once_with_little_memory(self):
        """Whoever finds no room waits for the others. What one that waits has from a file can be in the way of the one that goes on: then it is read again."""
        with zd.Model(Path(self.folder.name) / 'hybrid.zdram', 1, 0, 1) as m:
            least = m.stats()['least'] // 1_000_000 + 11
            texts = [line * (n // len(m.encode(line))) for line in (LINE, 'And then he went home. ', 'The game has a field. ', 'It was cold. ') for n in (300, 900, 2600)]
        with tempfile.TemporaryDirectory() as cache, self.server('hybrid', cache, '--memory', str(least), '--readings', '6', '--tied') as ask:
            def talk(who):
                some = random.Random(who)
                for _ in range(40):
                    ask(some.choice(texts) + 'Why ' + 'so ' * some.randrange(60) + '?', user=f'chat {some.randrange(9)}')
                return True
            with ThreadPoolExecutor(3) as pool:
                self.assertEqual(list(pool.map(talk, range(3))), [True] * 3)

    def test_beginnings_are_few(self):
        """So many of them stay, those that were used last, and the texts of conversations are none of them."""
        begin = self.long('compact', 200)
        with tempfile.TemporaryDirectory() as cache:
            with self.server('compact', cache) as ask:
                def files():
                    ask('Hi.', store=False)
                    return {p.name for p in Path(cache).iterdir()}
                ask(self.long('compact') + '?', user='one')
                talk = files()
                ask('0. ' + begin, max_tokens=0, store='always')
                first = files() - talk
                self.assertEqual((len(talk), len(first)), (1, 1))
                for i in range(1, 50):
                    ask(f'{i}. {begin}', max_tokens=0, store='always')
                now = files()
                self.assertEqual(len(now), 49)
                self.assertTrue(talk < now)
                self.assertFalse(first & now)

    def test_damaged(self):
        """A damaged file is not used, and does not stay."""
        begin = self.long('hybrid')
        with tempfile.TemporaryDirectory() as cache:
            with self.server('hybrid', cache) as ask:
                want = ask(begin + '?')[0]
            file, = Path(cache).iterdir()
            good = file.read_bytes()
            # The beginning, the checksum of the first part, a token (now it is another text), a record, the end.
            for at, stays in (0, False), (120, False), (160, True), (len(good) * 3 // 4, False), (len(good) - 1, False):
                bad = bytearray(good)
                bad[at] ^= 16
                file.write_bytes(bad)
                with self.server('hybrid', cache) as ask:
                    self.assertEqual(ask(begin + '?', store=False), (want, 0), at)
                self.assertEqual(file.exists(), stays, at)
            file.write_bytes(good[:len(good) // 2])
            with self.server('hybrid', cache) as ask:
                self.assertEqual(ask(begin + '?'), (want, 0))
            self.assertTrue(file.exists())  # a new one

    def test_room(self):
        """The files that were not used for the longest time go first."""
        begin = self.long('compact')
        with tempfile.TemporaryDirectory() as cache:
            with self.server('compact', cache) as ask:
                ask('1' + begin)
            file, = Path(cache).iterdir()
            limit = f'{3.5 * file.stat().st_size / 1e6:.3f}'
            with self.server('compact', cache, '--readings', limit, '--sessions', '1') as ask:
                for i in '2', '3', '1', '4':
                    ask(i + begin)
                self.assertEqual([ask(i + begin, store=False)[1] >= LEAST for i in '1234'], [True, False, True, True])
                self.assertEqual(len(list(Path(cache).iterdir())), 3)


if __name__ == '__main__':
    unittest.main()
