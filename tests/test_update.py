"""A newer version of the program: found, downloaded, checked, tried, put in the place of this one, and started. With a made-up site, and a
package made of the program itself."""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from newer import MAC, OWN, ROOT, WINDOWS, Site, number, offer, start
from test_program import PROGRAM


class Update(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(**({'ignore_cleanup_errors': True} if WINDOWS else {}))
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()
        self.here = self.package(self.at / 'here è qui')
        self.program = self.here / self.inside
        site, address = start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        self.env = dict(os.environ, ZERODRAM_FROM=address, ZERODRAM_FOLDER=str(self.at / 'models'))

    inside = 'Contents/Helpers/zerodram' if MAC else 'terminal/zerodram.exe' if WINDOWS else 'zerodram'

    def package(self, folder, version=None, says=None, name='test.update'):
        """What somebody has after the installation."""
        top = folder / ('ZeroDRAM.app' if MAC else 'ZeroDRAM')
        file = top / self.inside
        file.parent.mkdir(parents=True)
        shutil.copy(PROGRAM, file)
        if version:
            number(file, version, says)
        if MAC:
            (top / 'Contents' / 'MacOS').mkdir()
            shutil.copy('/usr/bin/true', top / 'Contents' / 'MacOS' / 'ZeroDRAM')
            (top / 'Contents' / 'Info.plist').write_text('<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleExecutable</key><string>ZeroDRAM</string><key>CFBundleIdentifier</key>'
                                                        f'<string>{name}</string><key>CFBundlePackageType</key><string>APPL</string></dict></plist>')
            for what in file, top:
                subprocess.run(['codesign', '--force', '--sign', '-', what], check=True, capture_output=True)
        else:
            if WINDOWS:
                shutil.copy(file, top / 'ZeroDRAM.exe')
            else:
                shutil.copy(ROOT / 'src' / 'reader.sh', top / 'zerodram-reader')
            for f in 'LICENSE', 'NOTICE', 'README.md', 'README.it.md':
                (top / f).write_text(f'{f} of {version}')
        return top

    def publish(self, version='9.9.9', change=lambda data: data, **more):
        offer(self.package(self.at / f'made {version} {len(Site.asked)}', version, **more), version, change)

    def run_update(self, *words):
        return subprocess.run([self.program, 'update', *words], capture_output=True, text=True, env=self.env, timeout=100)

    def version(self):
        return subprocess.run([self.program, 'version'], capture_output=True, text=True, check=True, timeout=60).stdout.strip()

    def left(self):
        return [str(p.relative_to(self.at)) for p in self.at.rglob('.zerodram-update')]

    def refused(self, word):
        r = self.run_update()
        self.assertEqual(r.returncode, 1, r)
        self.assertIn(word, r.stderr)
        self.assertEqual(self.version(), f'zerodram {OWN}')
        self.assertEqual(self.left(), [])

    def test_command(self):
        self.publish()
        r = self.run_update('--check')
        self.assertEqual((r.returncode, self.version()), (0, f'zerodram {OWN}'), r)
        self.assertRegex(r.stdout, r'there is 9\.9\.9: http://127\.0\.0\.1:\d+/releases/tag/v9\.9\.9\n$')
        self.assertEqual(len(Site.asked), 2, 'only the number')
        (self.here / 'own.zdram').write_text('mine')
        r = self.run_update()
        self.assertEqual((r.returncode, self.version()), (0, 'zerodram 9.9.9'), r)
        self.assertEqual({a for _, a in Site.asked}, {f'zerodram/{OWN}'})
        if MAC:  # the app as a whole, which nobody may change
            subprocess.run(['codesign', '--verify', '--deep', '--strict', self.here], check=True)
        else:
            self.assertEqual((self.here / 'own.zdram').read_text(), 'mine')
            self.assertEqual((self.here / 'LICENSE').read_text(), 'LICENSE of 9.9.9')
        r = self.run_update()
        self.assertEqual((r.returncode, r.stdout), (0, 'zerodram 9.9.9 is the newest version\n'), r)
        self.assertEqual(self.left(), [])

    def test_no_newer_one(self):
        for version in OWN, '1.0.0', '4.0', '3.99.99':
            Site.newest = version
            r = self.run_update()
            self.assertEqual((r.returncode, r.stdout), (0, f'zerodram {OWN} is the newest version\n'), r)
        Site.newest = 'nightly'
        self.refused('no answer about the newest version')
        self.env['ZERODRAM_FROM'] = ''
        self.refused('ZERODRAM_FROM is empty')
        self.env['ZERODRAM_FROM'] = 'http://127.0.0.1:9/latest'
        self.refused('onnect')

    def test_wrong_files(self):
        self.publish(change=lambda data: data[:-9] + bytes(9))
        self.refused('not arrived as it is on the server')
        self.publish(change=lambda data: data[:len(data) // 2])
        self.refused('not arrived as it is on the server')
        self.publish(says='8.8.8')  # another program than it should be
        self.refused('does not run on this computer')
        if MAC:
            self.publish(name='test.another')
            self.refused('another app')
        Site.files.pop('SHA256SUMS')
        self.refused('404')
        self.publish()
        Site.files['SHA256SUMS'] = b'0  other.zip\n'
        self.refused('no file for this computer')

    def test_places(self):
        """Only packages are exchanged, and only where that is allowed."""
        self.publish()
        r = subprocess.run([PROGRAM, 'update'], capture_output=True, text=True, env=self.env, timeout=100)
        self.assertEqual(r.returncode, 1)
        self.assertIn('does not come from a package', r.stderr)
        if not WINDOWS and os.getuid():
            closed = self.here.parent if MAC else self.here
            closed.chmod(0o555)
            try:
                self.refused('nobody but the administrator')
            finally:
                closed.chmod(0o755)

    def ask(self, what=None, code=200, path='/update'):
        r = urllib.request.Request(self.address + path, what and json.dumps(what).encode(), {'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(r, timeout=100) as a:
                self.assertEqual(code, 200)
                return json.load(a)
        except urllib.error.HTTPError as e:
            why = json.load(e)['error']['message']
            self.assertEqual(e.code, code, why)
            return why

    def port(self):
        """One that is free. Linux also gives those of a fixed range to connections, and keeps them for a minute after their end."""
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            return s.getsockname()[1]

    def serve(self, *more):
        port, words = self.port(), self.at / 'words.txt'
        self.address = f'http://127.0.0.1:{port}'
        with open(words, 'wb') as f:
            p = subprocess.Popen([self.program, 'serve', '--port', str(port), *more], env=self.env, stderr=f, stdin=subprocess.PIPE)
        self.addCleanup(p.wait, 20)
        self.addCleanup(p.terminate)
        self.addCleanup(p.stdin.close)

        def runs():
            self.assertIsNone(p.poll(), words.read_text(errors='replace'))
            return self.ask(path='/engine')['version'] == OWN
        self.until(runs)
        return p

    def until(self, f, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            try:
                if f():
                    return
            except OSError:
                pass
            time.sleep(.05)
        self.fail('that took too long')

    def test_page(self):
        """What the page does."""
        self.publish()
        p = self.serve(*(['--tied'] if WINDOWS else []))
        before = self.ask()
        self.assertEqual([before[k] for k in ('version', 'newest', 'newer', 'state', 'asks', 'error')], [OWN, '', False, '', True, ''])
        self.assertEqual(Site.asked, [], 'nobody is asked by itself')
        self.assertIn('no newer version', self.ask({'do': 'load'}, 409))
        self.assertIn('no new version', self.ask({'do': 'place'}, 409))
        self.ask({'do': 'something'}, 400)
        now = self.ask({'do': 'look'})
        self.assertEqual([now[k] for k in ('newest', 'newer', 'state', 'obstacle')], ['9.9.9', True, '', ''])
        self.assertRegex(now['page'], r'/releases/tag/v9\.9\.9$')
        Site.slow = True
        self.assertEqual(self.ask({'do': 'load'})['state'], 'loading')
        self.until(lambda: self.ask()['done'] > 0)
        self.assertLess(self.ask()['done'], self.ask()['bytes'])
        self.ask({'do': 'stop'})
        self.until(lambda: not self.ask()['state'])
        self.assertEqual((self.ask()['error'], self.left()), ('', []))
        Site.slow = False
        self.ask({'do': 'load'})
        self.until(lambda: self.ask()['state'] != 'loading')
        self.assertEqual([self.ask()[k] for k in ('state', 'error')], ['ready', ''])
        self.assertEqual(self.version(), f'zerodram {OWN}')
        placed = self.ask({'do': 'place'})
        self.assertEqual((placed['state'], placed['again'], self.version()), ('placed', not WINDOWS, 'zerodram 9.9.9'))
        if not WINDOWS:  # the same process goes on with the new program
            self.until(lambda: self.ask(path='/engine')['version'] == '9.9.9')
            self.assertFalse(self.ask(path='/engine')['settings']['alone'])
            self.assertIsNone(p.poll())
            self.until(lambda: not self.left())
            self.assertFalse(self.ask({'do': 'look'})['newer'])

    def test_tied(self):
        """Whoever has started the program starts it again."""
        self.publish()
        p = self.serve('--tied')
        self.assertTrue(self.ask(path='/engine')['settings']['alone'])  # it works for one person
        self.ask({'do': 'look'})
        self.ask({'do': 'load'})
        self.until(lambda: self.ask()['state'] == 'ready')
        placed = self.ask({'do': 'place'})
        self.assertEqual([placed['state'], placed['again']], ['placed', False])
        self.assertEqual(self.ask({'do': 'place'})['state'], 'placed', 'once more changes nothing')
        time.sleep(1)
        self.assertEqual(self.ask(path='/engine')['version'], OWN)
        p.stdin.close()
        p.wait(20)
        self.serve_new()

    def serve_new(self):
        global OWN
        own, OWN = OWN, '9.9.9'
        try:
            self.serve('--tied')
            self.until(lambda: not self.left())
        finally:
            OWN = own

    def test_others(self):
        """Whoever reaches a server for several computers does not change its program."""
        self.publish()
        self.env['ZERODRAM_KEY'] = 'k'
        port = self.port()
        p = subprocess.Popen([self.program, 'serve', '--host', '0.0.0.0', '--port', str(port)], env=self.env, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait, 20)
        self.addCleanup(p.terminate)

        def ask(what=None):
            r = urllib.request.Request(f'http://127.0.0.1:{port}/update', what, {'Content-Type': 'application/json', 'Authorization': 'Bearer k'})
            with urllib.request.urlopen(r, timeout=20) as a:
                return json.load(a)
        self.until(lambda: ask()['asks'] is False)
        with self.assertRaises(urllib.error.HTTPError) as e:
            ask(b'{"do":"look"}')
        self.assertEqual((e.exception.code, Site.asked), (403, []))


if __name__ == '__main__':
    unittest.main()
