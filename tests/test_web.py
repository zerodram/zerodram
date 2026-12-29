"""Pages of the internet for a question: what the server asks the program curl for, and what it refuses. Nothing here goes to the
internet: another program stands in for curl, and every website is a number."""
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_program import PROGRAM

SITE, OTHER = '93.184.215.14', '151.101.1.69'  # addresses that are not in any network of somebody's own
# What the other program answers. A link that is missing here has nobody who answers.
PAGES = {
    f'https://{SITE}/': ('200 OK', 'Content-Type: text/html; charset=windows-1252', 'città'.encode('windows-1252')),
    f'https://{SITE}/a?b=1&c=%20d': ('200 OK', 'content-type:text/plain', b'\0\r\n\r\nbytes'),
    f'https://{SITE}/none': ('404 Not Found', 'Content-Type: text/html', b'gone'),
    f'https://{SITE}/x/relative?q': ('302 Found', 'Location: ../y?z=1', b''),
    f'https://{SITE}/x/../y?z=1': ('307 Temporary Redirect', f'location: //{OTHER}/end', b'moved'),
    f'https://{OTHER}/end': ('200 OK', 'Content-Type: text/html\r\nX-Link: https://wrong.example/', b'there'),
    f'https://{SITE}/plain': ('301 Moved Permanently', f'Location: http://{OTHER}/end', b''),
    f'https://{SITE}/inside': ('302 Found', 'Location: https://192.168.1.1/admin', b''),
    f'https://{SITE}/round': ('302 Found', 'Location: /round', b''),
    f'https://{SITE}/big': ('200 OK', 'Content-Type: text/plain', b'x' * (13 << 20)),
    f'https://{SITE}/early': ('103 Early Hints\r\nLink: </a>\r\n\r\nHTTP/2 200', 'Content-Type: text/html', b'late'),
    f'https://{SITE}/odd': ('200 OK', 'Content-Type: text/\x01html\xe9', b'odd'),
}
CURL = '''#!%s
import json, os, sys, time
words = sys.argv[1:]
link = words[words.index('--url') + 1]
with open(%r, 'a') as f:
    f.write(json.dumps(words) + '\\n')
if link.endswith('/slow'):
    time.sleep(30)
pages = json.load(open(%r))
if link not in pages:
    sys.exit('curl: (7) Failed to connect')
status, lines, content = pages[link]
sys.stdout.buffer.write(('HTTP/1.1 ' + status + '\\r\\n' + lines + '\\r\\n\\r\\n').encode('latin1') + bytes.fromhex(content))
'''


def stand_in(folder, pages):
    """A program curl in this folder, and the environment in which it is the one that is found."""
    folder = Path(folder)
    (folder / 'pages.json').write_text(json.dumps({k: (a, b, c.hex()) for k, (a, b, c) in pages.items()}))
    (folder / 'curl').write_text(CURL % (sys.executable, str(folder / 'asked'), str(folder / 'pages.json')))
    (folder / 'curl').chmod(0o755)
    return dict(os.environ, PATH=f'{folder}:{os.environ["PATH"]}')


@unittest.skipIf(sys.platform == 'win32', 'only a program can stand in for curl there, and not a script')
class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = tempfile.TemporaryDirectory()
        cls.process, cls.port = cls.start()

    @classmethod
    def start(cls, *options, **more):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        folder = Path(cls.box.name, 'models')
        folder.mkdir(exist_ok=True)
        p = subprocess.Popen([PROGRAM, 'serve', str(folder), '--port', str(port), *options], env={**stand_in(cls.box.name, PAGES), **more}, stderr=subprocess.PIPE)
        for _ in range(200):
            try:
                socket.create_connection(('127.0.0.1', port), 1).close()
                return p, port
            except OSError:
                time.sleep(.05)
        raise RuntimeError('no answer')

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.communicate(timeout=20)
        cls.box.cleanup()
        assert cls.process.returncode == 0

    def asked(self):
        """What the program was started with since the last time."""
        f = Path(self.box.name, 'asked')
        out = [json.loads(line) for line in f.read_text().splitlines()] if f.exists() else []
        f.unlink(missing_ok=True)
        return out

    def web(self, link, port=None, head={}, **more):
        c = http.client.HTTPConnection('127.0.0.1', port or self.port, timeout=30)
        c.request('POST', '/web', json.dumps({'link': link, **more}), {'Content-Type': 'application/json', **head})
        r = c.getresponse()
        text = r.read()
        c.close()
        return r.status, r.headers, text

    def test_page(self):
        self.asked()
        code, head, text = self.web(f'https://{SITE}', language='it,en;q=.6')
        self.assertEqual((code, head['x-status'], head['x-type'], head['x-link'], text), (200, '200', 'text/html; charset=windows-1252', f'https://{SITE}/', 'città'.encode('windows-1252')))
        self.assertEqual((head['content-type'], head['x-content-type-options']), ('application/octet-stream', 'nosniff'))  # a browser never runs it
        words, = self.asked()
        after = lambda name: words[words.index(name) + 1]
        self.assertEqual((words[0], after('--proto'), after('--resolve'), after('--url')), ('-q', '=https', f'{SITE}:443:{SITE}', f'https://{SITE}/'))
        self.assertIn('Accept-Language: it,en;q=.6', words)
        self.assertFalse({'--location', '-L', '--insecure', '-k', '--cookie', '-b'} & set(words))
        self.assertEqual([w for w in words if os.environ.get('USER', '?') in w or 'erodram' in w.lower()], [])  # nobody learns who asks
        code, head, text = self.web(f'http://{SITE.upper()}:80/a?b=1&c=%20d#part')  # almost every website has an encrypted connection, too
        self.assertEqual((code, head['x-link'], text), (200, f'https://{SITE}/a?b=1&c=%20d', b'\0\r\n\r\nbytes'))
        self.assertEqual(self.web(f'https://{SITE}/none')[1]['x-status'], '404')
        self.assertEqual(self.web(f'https://{SITE}/early')[2], b'late')
        self.assertEqual(self.web(f'https://{SITE}/odd')[1]['x-type'], 'text/ html ')
        self.assertEqual(len(self.web(f'https://{SITE}/big')[2]), 12 << 20)

    def test_redirections(self):
        self.asked()
        code, head, text = self.web(f'https://{SITE}/x/relative?q')
        self.assertEqual((code, head.get_all('x-link'), text), (200, [f'https://{OTHER}/end'], b'there'))
        self.assertEqual([w[w.index('--resolve') + 1] for w in self.asked()], [f'{SITE}:443:{SITE}'] * 2 + [f'{OTHER}:443:{OTHER}'])
        self.assertEqual(self.web(f'https://{SITE}/plain')[2], b'there')
        self.asked()
        code, _, text = self.web(f'https://{SITE}/inside')  # a website must not send us to the router
        self.assertEqual((code, 'own network' in text.decode(), len(self.asked())), (400, True, 1))
        code, _, text = self.web(f'https://{SITE}/round')
        self.assertEqual((code, 'circle' in text.decode()), (502, True))
        code, _, text = self.web(f'https://{SITE}/missing')
        self.assertEqual((code, 'Failed to connect' in text.decode()), (502, True))

    def test_refused(self):
        self.asked()
        for host in ('127.0.0.1', '127.1', '0x7f.1', '0177.0.0.1', '0x7f.0.0.0x1', '93.184.215.014', '127.0.0.1.', '1.2.3', '10.0.0.1', '100.64.0.1', '169.254.169.254', '172.16.0.1', '172.31.255.255', '192.168.1.1', '0.0.0.0', '224.0.0.1', '255.255.255.255', '192.0.2.1'):
            self.assertEqual((host, self.web(f'https://{host}/')[0]), (host, 400))
        for link in ('', 'x', 'file:///etc/passwd', 'ftp://93.184.215.14/', 'https://', 'https:///x', 'https://localhost/', 'https://[::1]/', 'https://user@93.184.215.14/', 'https://93.184.215.14:22/',
                     'https://93.184.215.14/a b', 'https://93.184.215.14/\n--output x', 'https://93.184.215.14/é', 'https://-x/', '--output', 'https://93.184.215.14/' + 'x' * 5000, 7, None):
            self.assertEqual((link, self.web(link)[0]), (link, 400))
        self.assertEqual(self.web(f'https://{SITE}/', language='it\r\nCookie: x')[0], 400)
        self.assertEqual(self.asked(), [])  # nobody was asked for any of them
        self.assertEqual(self.web(f'https://{SITE}/', head={'Origin': 'https://evil.example'})[0], 403)

    def test_for_this_computer_only(self):
        p, port = self.start('--host', '0.0.0.0', ZERODRAM_KEY='x')
        try:
            self.assertEqual(self.web(f'https://{SITE}/', port, {'Authorization': 'Bearer x'})[0], 403)
        finally:
            p.terminate()
            p.communicate(timeout=20)

    def test_hang_up(self):
        """Nobody waits for the page any more: the other program ends, too."""
        s = socket.create_connection(('127.0.0.1', self.port))
        body = json.dumps({'link': f'https://{SITE}/slow'}).encode()
        s.sendall(b'POST /web HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
        there = lambda: subprocess.run(['pgrep', '-f', f'{SITE}/slow'], capture_output=True).stdout != b''
        for wanted in True, False:
            end = time.time() + 10
            while there() != wanted:
                self.assertLess(time.time(), end)
                time.sleep(.05)
            s.close()


if __name__ == '__main__':
    unittest.main()
