"""install.sh with a made-up release: it puts the program into its place, renews it, and changes nothing if something is wrong."""
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / 'install.sh'


@unittest.skipIf(sys.platform == 'win32', 'for macOS and Linux')
class Install(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()
        for name in 'release', 'home', 'bin', 'apps':
            (self.at / name).mkdir()
        self.publish('9.9.9')

    def program(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('#!/bin/sh\n' + text + '\n')
        path.chmod(0o755)

    def publish(self, version):
        """A release with a program that only knows its version."""
        shutil.rmtree(self.at / 'make', ignore_errors=True)
        release, sums = self.at / 'release', []
        self.program(self.at / 'make' / 'ZeroDRAM' / 'zerodram', f'echo "zerodram {version}"')
        for kind in 'x86_64', 'aarch64':
            with tarfile.open(release / f'ZeroDRAM-linux-{kind}.tar.gz', 'w:gz') as t:
                t.add(self.at / 'make' / 'ZeroDRAM', 'ZeroDRAM')
        if sys.platform == 'darwin':
            app = self.at / 'make' / 'ZeroDRAM.app'
            self.program(app / 'Contents' / 'Helpers' / 'zerodram', f'echo "zerodram {version}"')
            self.program(app / 'Contents' / 'MacOS' / 'ZeroDRAM', 'sleep 60')
            (app / 'Contents' / 'Info.plist').write_text('<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleExecutable</key><string>ZeroDRAM</string><key>CFBundleIdentifier</key>'
                                                        '<string>test.install</string><key>CFBundlePackageType</key><string>APPL</string></dict></plist>')
            subprocess.run(['codesign', '--force', '--deep', '--sign', '-', app], check=True, capture_output=True)
            (release / 'ZeroDRAM-mac.zip').unlink(missing_ok=True)
            subprocess.run(['ditto', '-c', '-k', '--keepParent', app, release / 'ZeroDRAM-mac.zip'], check=True)
        for f in sorted(release.iterdir()):
            if f.name != 'SHA256SUMS':
                sums.append(f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n')
        (release / 'SHA256SUMS').write_text(''.join(sums))

    def run_script(self, system, machine='x86_64', **more):
        self.program(self.at / 'bin' / 'uname', f'[ "$1" = -m ] && echo {machine} || echo {system}')
        env = dict(PATH=f'{self.at}/bin:{os.environ["PATH"]}', HOME=str(self.at / 'home'), ZERODRAM_FROM=f'file://{self.at}/release', ZERODRAM_APPS=str(self.at / 'apps')) | more
        return subprocess.run(['sh'], input=SCRIPT.read_text(), env=env, capture_output=True, text=True, timeout=60)

    def left(self):
        return sorted(str(p.relative_to(self.at)) for top in ('home', 'apps') for p in (self.at / top).rglob('.zerodram.*'))

    def test_linux(self):
        for version, machine in ('9.9.9', 'x86_64'), ('9.9.10', 'aarch64'):
            self.publish(version)
            r = self.run_script('Linux', machine)
            self.assertEqual((r.returncode, f'zerodram {version} is ready' in r.stdout), (0, True), r.stderr)
            link = self.at / 'home' / '.local' / 'bin' / 'zerodram'
            self.assertEqual(link.resolve(), self.at / 'home' / '.local' / 'share' / 'zerodram' / 'program' / 'zerodram')
            self.assertEqual(subprocess.run([link], capture_output=True, text=True).stdout, f'zerodram {version}\n')
            self.assertIn(f'{link} serve --open', r.stdout)
            self.assertEqual(self.left(), [])

    def test_wrong(self):
        """Another file, none, a program that does not run here, another system: a reason, and the version from before stays."""
        self.assertEqual(self.run_script('Linux').returncode, 0)
        link, archive = self.at / 'home' / '.local' / 'bin' / 'zerodram', self.at / 'release' / 'ZeroDRAM-linux-x86_64.tar.gz'
        good, sums = archive.read_bytes(), self.at / 'release' / 'SHA256SUMS'

        def broken():
            self.program(self.at / 'make' / 'ZeroDRAM' / 'zerodram', 'exit 1')
            with tarfile.open(archive, 'w:gz') as t:
                t.add(self.at / 'make' / 'ZeroDRAM', 'ZeroDRAM')
            sums.write_text(f'{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n')
        for change, words in ((lambda: archive.write_bytes(good + b'x'), 'not the one of the release'), (archive.unlink, 'The download has failed'), (broken, 'does not run here'),
                              (sums.unlink, 'The checksums cannot be loaded')):
            change()
            with self.subTest(words):
                r = self.run_script('Linux')
                self.assertEqual((r.returncode, words in r.stderr, self.left()), (1, True, []), r.stderr)
                self.assertEqual(subprocess.run([link], capture_output=True, text=True).stdout, 'zerodram 9.9.9\n')
        for system, machine, words in ('Linux', 'riscv64', 'no finished program for riscv64'), ('MINGW64_NT', 'x86_64', 'For Windows'):
            r = self.run_script(system, machine)
            self.assertEqual((r.returncode, words in r.stderr), (1, True), r.stderr)

    @unittest.skipUnless(sys.platform == 'darwin', 'for macOS')
    def test_mac(self):
        app = self.at / 'apps' / 'ZeroDRAM.app'
        for version in '9.9.9', '9.9.10':
            self.publish(version)
            r = self.run_script('Darwin')
            self.assertEqual((r.returncode, r.stdout.splitlines()[-1]), (0, f'zerodram {version} is in {self.at}/apps'), r.stderr)
            self.assertEqual((self.left(), [p.name for p in app.parent.iterdir()]), ([], ['ZeroDRAM.app']))
        subprocess.run(['chflags', 'uchg', app], check=True)  # one that must not be replaced stays, and there is a reason
        r = self.run_script('Darwin')
        subprocess.run(['chflags', 'nouchg', app], check=True)
        self.assertEqual((r.returncode, 'App Management' in r.stderr, self.left()), (1, True, []), r.stderr)
        self.assertEqual(subprocess.run([app / 'Contents' / 'Helpers' / 'zerodram'], capture_output=True, text=True).stdout, 'zerodram 9.9.10\n')
        with subprocess.Popen([app / 'Contents' / 'MacOS' / 'ZeroDRAM']) as p:  # an app that is open is left alone
            r = self.run_script('Darwin')
            p.kill()
        self.assertEqual((r.returncode, 'is open' in r.stderr, self.left()), (1, True, []), r.stderr)


if __name__ == '__main__':
    unittest.main()
