"""A made-up site with a newer version of the program, for test_update.py and update_app.py. The newer version is the same file with
another number in it."""
import hashlib
import http.server
import os
import re
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
OWN = re.search(r'ZD_VERSION "(.*)"', (ROOT / 'include' / 'zerodram.h').read_text())[1]
MAC, WINDOWS = sys.platform == 'darwin', sys.platform == 'win32'


class Site(http.server.BaseHTTPRequestHandler):
    """As GitHub does it: the address of the newest version leads to the one of that version, and this one to the file."""
    protocol_version = 'HTTP/1.1'
    files, newest, slow, asked = {}, '9.9.9', False, []

    def do_GET(self):
        self.asked.append((self.path, self.headers['User-Agent']))
        *_, kind, name = self.path.split('/')
        to = {'latest': f'/old/name/{name}', 'name': f'/releases/download/v{self.newest}/{name}', 'v' + self.newest: f'/files/{name}'}.get(kind)
        if to:
            self.send_response(302)
            self.send_header('Location', f'http://127.0.0.1:{self.server.server_port}{to}')
            self.send_header('Content-Length', '0')
            return self.end_headers()
        if name not in self.files:
            return self.send_error(404)
        content = self.files[name]
        if 'Range' in self.headers:
            a, b = (int(x) for x in self.headers['Range'][6:].split('-'))
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {a}-{b}/{len(content)}')
            content = content[a:b + 1]
        else:
            self.send_response(200)
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        try:
            for i in range(0, len(content), 1 << 16):
                self.wfile.write(content[i:i + (1 << 16)])
                time.sleep(.05 * self.slow)
        except OSError:
            pass

    def log_message(self, *a):
        pass


def number(path, version, says=None):
    """The program with another version number, which must have as many characters."""
    data = path.read_bytes()
    assert len(version) == len(OWN) and data.count(OWN.encode())
    path.write_bytes(data.replace(f'zerodram {OWN}'.encode(), f'zerodram {says or version}'.encode()).replace(OWN.encode(), version.encode()))


def start():
    """The site, and its address for ZERODRAM_FROM."""
    Site.files, Site.newest, Site.slow, Site.asked = {}, '9.9.9', False, []
    site = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site)
    site.handle_error = lambda *a: None  # whoever does not want any more just goes
    threading.Thread(target=site.serve_forever, daemon=True).start()
    return site, f'http://127.0.0.1:{site.server_port}/latest'


def offer(top, version, change=lambda data: data):
    """The site has this app, or this folder of a package, as its newest version."""
    name = 'ZeroDRAM-mac.zip' if MAC else 'ZeroDRAM-windows.zip' if WINDOWS else f'ZeroDRAM-linux-{os.uname().machine}.tar.gz'
    file = top.parent / name
    if MAC:
        subprocess.run(['ditto', '-c', '-k', '--keepParent', top, file], check=True)
    elif WINDOWS:
        with zipfile.ZipFile(file, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in top.rglob('*'):
                z.write(f, f.relative_to(top.parent))
    else:
        with tarfile.open(file, 'w:gz') as t:
            t.add(top, 'ZeroDRAM')
    data = file.read_bytes()
    Site.files = {name: change(data), 'SHA256SUMS': f'{"0" * 64}  another.zip\n{hashlib.sha256(data).hexdigest()}  {name}\n'.encode()}
    Site.newest = version
