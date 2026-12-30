"""Layers that see only the last tokens. A long conversation gives back their old records, and nothing of what it computes changes."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

import guests
import synthetic
import test_server
import zerodram as zd
from test_engine import tokens

LINE = 'Tell me more. '
MUSE = dict(experts=0, heads=16, hidden=256, layers=4, ways=synthetic.GATED | synthetic.CLOSED, muse=dict(least=1e-8, cap=20., free=4))
KINDS = dict(
    experts=dict(ways=synthetic.RAW, window=40, layers=4),
    short=dict(ways=synthetic.RAW | synthetic.SINKS, window=128, head=64, heads=6, kv=3, layers=3),
    closed=MUSE | dict(window=300),
    wide=MUSE | dict(window=64, dim=128, kv=2, layers=5))


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.path = Path(cls.folder.name)
        for i, (name, shape) in enumerate(KINDS.items()):
            synthetic.large(cls.path / f'{name}.zdram', 90 + i, calm=True, positions=8192, **shape)
        guests.small(cls.path / 'guest.zdram', window=100, layers=4, vocab=1024, positions=8192)

    @classmethod
    def tearDownClass(cls):
        zd.core.library().zd_lose(1024)
        cls.folder.cleanup()

    def test_same_states(self):
        """A text in one part or in several, then single tokens and branches, going back, and a copy. The numbers of a GGUF file depend on the parts."""
        lose, ids = zd.core.library().zd_lose, tokens(5, 2000)
        for name in *KINDS, 'guest':
            with zd.Model(self.path / f'{name}.zdram', 3) as m:
                def way(cuts):
                    """What comes out, and how much memory the conversation had at its end."""
                    out = []
                    with m.session(4096) as s:
                        for a, b in zip([0, *cuts], [*cuts, 1700]):
                            out.append(s.append(ids[a:b]))
                        out += [s.append(ids[i:i + 1]) for i in range(1700, 1760)]
                        size = s.size()
                        for i in range(1760, 1800, 8):
                            out.extend(s.tree(ids[i:i + 8], [-1, 0, 1, 2, 1, 4, 5, 0]))
                            s.keep([0, 1, 4, 5])
                        s.rewind(1700)  # where the last text ended
                        with s.fork() as copy:
                            out += [copy.append(ids[1800:1900]), s.append(ids[1900:2000]), copy.append(ids[:1])]
                        out.append(s.append(ids[1:2]))
                        s.rewind(0)
                        out.append(s.append(ids[:500]))
                    return np.array(out), size
                for cuts in [], [900], [33, 1000, 1699]:
                    if not cuts or name == 'guest':
                        lose(1 << 20)
                        want, most = way(cuts)
                        want = want[len(cuts):]
                    for more in 0, 100, 700:
                        with self.subTest(name=name, more=more, cuts=cuts):
                            lose(more)
                            got, size = way(cuts)
                            self.assertTrue(np.array_equal(got[len(cuts):], want))
                            self.assertLess(size, .9 * most if more < 700 else most)

    def test_too_far(self):
        """Where a conversation cannot go on it says so, and stays as it is."""
        lose, ids = zd.core.library().zd_lose, tokens(6, 3000)
        for name, shape in KINDS.items():
            with self.subTest(name=name), zd.Model(self.path / f'{name}.zdram', 3) as m, m.session(4096) as s, m.session(4096) as other:
                lose(1 << 20)
                other.append(ids[:2900])
                want = other.append(ids[2900:2910])
                near = shape['window'] + 200
                other.rewind(1000)
                back = other.append(ids[2000:2010])
                lose(150)
                s.append(ids[:1000])
                for i in range(1000, 2900, 100):  # as answers grow
                    zd.run([(s, ids[i:i + 100])])
                for n in 1000 + near, 2900 - near - 400, 100, 1:
                    with self.assertRaisesRegex(zd.Error, 'given back'):
                        s.rewind(n)
                self.assertTrue(np.array_equal(s.append(ids[2900:2910]), want))
                # The place where zd_append ended, and some tokens before it
                s.rewind(2910 - 100)
                s.append(ids[2810:2910])
                self.assertTrue(np.array_equal(s.append(ids[2910:2911]), m.session(4096).append(ids[:2911])))

    def test_server(self):
        """A question that shares only the beginning of a long conversation: the rest is read again."""
        name = self.path / 'text.zdram'
        synthetic.large(name, 95, calm=True, positions=8192, text=synthetic.tokenizer(np.random.default_rng(3))[0], **KINDS['experts'])
        with zd.Model(name, 1) as m:
            count = len(m.encode(LINE))
        long = LINE * (4000 // count)
        half = long[:len(long) // 3] + 'But why?'

        class Server(test_server.Server):
            model = str(name)

        def ask(prompt, n=12):
            r = Server.json(dict(prompt=prompt, max_tokens=n, temperature=0), '/v1/completions')
            return r['choices'][0]['text'], r['usage']['prompt_tokens_details']['cached_tokens']
        with tempfile.TemporaryDirectory() as cache:
            for turn in range(2):  # the second program has the readings of the first one
                answers = []
                for texts in [long + '?'], [half], [long + '?', half, long + '!', long + '? No.']:
                    p = Server.start('--no-neural', '--readings', '200' if turn or len(texts) > 1 else '0', env=dict(ZERODRAM_CACHE=cache))
                    try:
                        answers.append([ask(t) for t in texts])
                    finally:
                        p.terminate()
                        p.communicate(timeout=20)
                (long_, _), (half_, _) = answers[0][0], answers[1][0]
                with self.subTest(turn=turn):
                    self.assertEqual([a for a, _ in answers[2][:2]], [long_, half_])
                    self.assertGreater(answers[2][2][1], 3800)
                    self.assertGreater(answers[2][3][1], 3800)


if __name__ == '__main__':
    unittest.main()
