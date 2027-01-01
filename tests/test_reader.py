"""Documents for models that read only text: PDF files, scans, pictures, office files, and files that are not what they say."""
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
import zipfile
import zlib
from pathlib import Path

import numpy as np

import test_server
from test_program import PROGRAM

MAC, WINDOWS = sys.platform == 'darwin', sys.platform == 'win32'
READER = Path(PROGRAM).with_name('zerodram-reader' + '.exe' * WINDOWS)
LINES = ['The bridge was opened in 1874', 'by the engineer Clara Benz.', 'It is 312 metres long.']


def pdf(pages, picture=None):
    """pages: lists of lines. picture: a JPEG file with its width and height, on every page without lines."""
    objects = [b'<</Type/Catalog/Pages 2 0 R>>', None, b'<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>']
    if picture:
        data, w, h = picture
        objects.append(b'<</Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length %d>>stream\n%b\nendstream' % (w, h, len(data), data))
    kids = []
    for lines in pages:
        text = b'q 595 0 0 842 0 0 cm /P Do Q' if picture and not lines else b'BT /F %d Tf 60 740 Td 34 TL ' % (24 if max(map(len, lines), default=0) < 40 else 9) + b' '.join(b'(%b) Tj T*' % s.replace('(', '\\(').replace(')', '\\)').encode() for s in lines) + b' ET'
        objects.append(b'<</Length %d>>stream\n%b\nendstream' % (len(text), text))
        objects.append(b'<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents %d 0 R/Resources<</Font<</F 3 0 R>>%b>>>>' % (len(objects), b'/XObject<</P 4 0 R>>' if picture else b''))
        kids.append(b'%d 0 R' % len(objects))
    objects[1] = b'<</Type/Pages/Count %d/Kids[%b]>>' % (len(kids), b' '.join(kids))
    out, places = b'%PDF-1.4\n', []
    for i, o in enumerate(objects):
        places.append(len(out))
        out += b'%d 0 obj\n%b\nendobj\n' % (i + 1, o)
    table = b''.join(b'%010d 00000 n \n' % p for p in places)
    return out + b'xref\n0 %d\n0000000000 65535 f \n%btrailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, table, len(objects) + 1, len(out))


def docx(lines):
    body = ''.join(f'<w:p><w:r><w:t>{s}</w:t></w:r></w:p>' for s in lines)
    space = 'http://schemas.openxmlformats.org/'
    with tempfile.TemporaryFile() as f:
        with zipfile.ZipFile(f, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('[Content_Types].xml', f'<Types xmlns="{space}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                       '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
            z.writestr('_rels/.rels', f'<Relationships xmlns="{space}package/2006/relationships"><Relationship Id="r" Type="{space}officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
            z.writestr('word/document.xml', f'<w:document xmlns:w="{space}wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
        f.seek(0)
        return f.read()


def pixels(data, most):
    with tempfile.TemporaryFile() as f:
        f.write(data)
        f.seek(0)
        out = subprocess.run([READER, '--pixels', str(most)], stdin=f, capture_output=True, timeout=60).stdout
    head, width, height, steps, rest = *out.split(maxsplit=4)[:4], out[out.index(b'255') + 4:]
    assert (head, steps, len(rest)) == (b'P6', b'255', 3 * int(width) * int(height)), out[:200]
    return np.frombuffer(rest, 'u1').reshape(int(height), int(width), 3)


@unittest.skipUnless(READER.exists() and (MAC or WINDOWS or all(map(shutil.which, ('pdftotext', 'pdftoppm', 'tesseract')))), 'there is no reader')
class Reader(unittest.TestCase):
    call, json, get = (classmethod(getattr(test_server.Server, k).__func__) for k in ('call', 'json', 'get'))
    raw = test_server.Server.raw

    @classmethod
    def setUpClass(cls):
        cls.box = tempfile.TemporaryDirectory()
        cls.process, cls.port = cls.start()
        folder = Path(cls.box.name)
        (folder / 'x.pdf').write_bytes(pdf([LINES]))
        if MAC:
            subprocess.run(['sips', '-s', 'format', 'jpeg', '-z', '1684', '1190', 'x.pdf', '--out', 'x.jpg'], cwd=folder, check=True, stdout=subprocess.DEVNULL)
        elif WINDOWS:
            with open(folder / 'x.pdf', 'rb') as f, open(folder / 'x.jpg', 'wb') as to:
                subprocess.run([READER, '--page', '1'], stdin=f, stdout=to, check=True)
        else:
            subprocess.run(['pdftoppm', '-jpeg', '-scale-to-x', '1190', '-scale-to-y', '1684', '-singlefile', 'x.pdf', 'x'], cwd=folder, check=True)
        cls.picture = (folder / 'x.jpg').read_bytes()
        cls.high, cls.wide, _ = pixels(cls.picture, 1e7).shape
        cls.scan = cls.picture, cls.wide, cls.high

    @classmethod
    def start(cls, *options, **env):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([PROGRAM, 'serve', cls.box.name, '--port', str(port), *options], env=dict(os.environ, **env), stderr=subprocess.PIPE)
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

    def read(self, name, content, **head):
        status, text = self.call(raw=content, path='/read', head={'X-Name': urllib.parse.quote(name)} | {f'X-{k}': v for k, v in head.items()})
        self.assertEqual(status, 200, text)
        try:
            return [json.loads(line) for line in text.splitlines()]
        except ValueError:
            self.fail(text)

    @unittest.skipUnless(MAC, 'only Apple prepares its recognition')
    def test_ready(self):
        """The system prepares its recognition once. Who needs it at the same time waits, and nothing unfinished stays behind."""
        reader = Path(PROGRAM).with_name('zerodram-reader')
        with tempfile.TemporaryDirectory() as home:
            env, cache = dict(os.environ, CFFIXED_USER_HOME=home), Path(home) / 'Library/Caches/zerodram-reader'
            others = [subprocess.Popen([reader, '--ready'], env=env) for _ in range(2)]
            with open(Path(self.box.name) / 'x.jpg', 'rb') as f:
                r = subprocess.run([reader, 'x.jpg'], stdin=f, env=env, stdout=subprocess.PIPE)
            self.assertEqual([r.returncode] + [p.wait() for p in others], [0, 0, 0])
            self.assertIn('1874', json.loads(r.stdout)['text'])
            self.assertEqual((len(list(cache.glob('ready-*'))), list(cache.rglob('*.tmp.*'))), (1, []))

    def test_pdf(self):
        self.assertTrue(self.get('/engine')['reader'])
        pages = self.read('Übersicht (1).pdf', pdf([LINES, ['Second "page" \\\\ here, and it has enough words'], LINES]))
        self.assertEqual(sorted((p['page'], p['pages'], p['seen']) for p in pages), [(1, 3, WINDOWS), (2, 3, WINDOWS), (3, 3, WINDOWS)])
        if WINDOWS:  # it recognises every page
            return self.assertSeen(next(p for p in pages if p['page'] == 3))
        for line in LINES:
            self.assertIn(line, pages[0]['text'])
        self.assertIn('Second "page" \\ here', pages[1]['text'])

    def assertSeen(self, page):
        """The words are right. A program that reads pictures may miss a space."""
        for line in LINES:
            self.assertIn(line.replace(' ', ''), page['text'].replace(' ', ''))

    def test_scan(self):
        pages = sorted(self.read('scan.pdf', pdf([[], []], self.scan)), key=lambda p: p['page'])
        self.assertEqual([(p['page'], p['pages'], p['seen']) for p in pages], [(1, 2, True), (2, 2, True)])
        self.assertSeen(pages[1])

    def test_scans_between_pages(self):
        """Pages with a text do not wait for those that must be recognised."""
        pages = self.read('mixed.pdf', pdf([[], LINES, [], [], LINES, [], LINES, []], self.scan))
        self.assertEqual(sorted((p['page'], p['seen']) for p in pages), [(i + 1, WINDOWS or x == 's') for i, x in enumerate('stsststs')])
        if MAC:
            self.assertEqual([p['page'] for p in pages if not p['seen']], [2, 5, 7])
            self.assertFalse(any(p['seen'] for p in pages[:2]), pages)
        for p in pages:
            self.assertSeen(p)

    @unittest.skipUnless(MAC, 'only Apple has a quick way to look')
    def test_quick_look(self):
        """Many scans: first some words of every page, then all of them, and those before the others that somebody waits for."""
        content, lines = pdf([[]] * 40, self.scan), []
        with socket.create_connection(('127.0.0.1', self.port), 60) as s:
            s.sendall(b'POST /read HTTP/1.1\r\nHost: localhost\r\nX-Name: x.pdf\r\nX-Read: this\r\nContent-Length: %d\r\n\r\n%b' % (len(content), content))
            with s.makefile('rb') as f:
                while f.readline().strip():
                    pass
                for line in f:
                    lines.append(json.loads(line))
                    if len(lines) == 1:
                        self.json(dict(read='this', pages=[38, 39]), '/read/first')
        sure = [p['page'] for p in lines if not p.get('rough')]
        self.assertEqual(sorted(sure), list(range(1, 41)))
        # The first pages are recognised while the others are still being counted, so one of them may come before the quick looks.
        self.assertGreater(sum(p.get('rough', False) for p in lines[:20]), 10, [(p['page'], p.get('rough')) for p in lines])
        self.assertLess(max(map(sure.index, (38, 39))), 12, sure)
        last = {p['page']: p for p in lines}
        self.assertFalse(any(p.get('rough') for p in last.values()))  # nothing worse comes after something better
        for p in last.values():
            self.assertSeen(p)
        for bad in dict(read='this'), dict(read=1, pages=[1]), dict(read='this', pages=['x']), dict(read='this', pages=[0]):
            self.assertEqual(self.call(bad, '/read/first')[0], 400, bad)
        self.json(dict(read='another', pages=[1]), '/read/first')  # it has ended, or never began

    @unittest.skipUnless(MAC, 'elsewhere a page takes less than a second or more, as it likes')
    def test_kept(self):
        """What was recognised once is there at once the next time, until its chat is deleted."""
        content = pdf([[]] * 24, self.scan)
        with tempfile.TemporaryDirectory() as cache:
            kept = lambda: list(Path(cache).rglob('*.seen'))
            process, port = self.start('--readings', '100', ZERODRAM_CACHE=cache)
            old, type(self).port = self.port, port
            try:
                self.read('x.pdf', content, Keep='no', User='a')
                self.assertEqual(kept(), [])
                first = self.read('x.pdf', content, User='a')
                self.assertEqual(len(kept()), 1)
                self.assertEqual(kept()[0].stat().st_mode & 0o777, 0o600)
                begin = time.time()
                again = self.read('y.pdf', content, User='b')
                self.assertLess(time.time() - begin, .5)
                self.assertEqual(sorted(p['page'] for p in again), list(range(1, 25)))
                self.assertEqual({p['page']: p for p in again}, {p['page']: p for p in first if not p.get('rough')})
                self.json(dict(user='a'), '/engine/readings')
                self.assertEqual(kept(), [])
            finally:
                type(self).port = old
                process.terminate()
                process.communicate(timeout=20)

    @unittest.skipUnless(MAC, 'pdftotext does it in its own way')
    def test_lines_of_a_paragraph(self):
        """They become one line. Lists, tables and programs stay as they are."""
        text = ['The bridge', 'The bridge over the river was opened in the year 1874 (the', 'engineer was Clara Benz), and it is made of iron and of some-',
                'thing else that nobody has written down in any of the docu-', 'ments of the town. It is 312 metres long.', 'In 1901 a tram came.', 'first point', 'second point', 'and the last one']
        page, = self.read('text.pdf', pdf([text]))
        self.assertEqual(page['text'].split('\n'), [text[0], ' '.join(text[1:3])[:-1] + 'thing else that nobody has written down in any of the documents of the town. It is 312 metres long.', *text[5:]])
        code = ['int main() {', '    const int first = 1, second = first + 41, third = second * 2;', 'return third;', '}', 'void other(int a, int b, int c, int d, int e, int f);']
        page, = self.read('code.pdf', pdf([code]))
        self.assertEqual([s.strip() for s in page['text'].split('\n')], [s.strip() for s in code])

    def test_picture(self):
        page, = self.read('photo.JPG', self.picture)
        self.assertTrue(page['seen'])
        self.assertSeen(page)

    def test_page(self):
        """A page of a PDF as a picture, for a model that sees."""
        def page(data, number):
            with tempfile.TemporaryFile() as f:
                f.write(data)
                f.seek(0)
                return subprocess.run([READER, '--page', str(number)], stdin=f, capture_output=True, timeout=60)
        file = pdf([LINES, [], ['The bridge was opened in 1874'] * 9])
        found = [page(file, k) for k in (1, 2, 3)]
        self.assertEqual([(r.returncode, r.stdout[:3]) for r in found], [(0, b'\xff\xd8\xff')] * 3)
        dark = [(pixels(r.stdout, 1e7) < 128).mean() for r in found]
        self.assertTrue(dark[1] == 0 < dark[0] < dark[2] < .1, dark)
        height, width, _ = pixels(found[0].stdout, 1e7).shape
        self.assertAlmostEqual(height / width, 842 / 595, 2)
        self.assertTrue(1.4e6 < height * width < 1.8e6, (height, width))
        for data, number in ((file, 4), (b'%PDF-1.4 but nothing else', 1), (self.picture, 1)):
            r = page(data, number)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('error', json.loads(r.stdout))

    def test_pixels(self):
        """What a model sees: upright, on white, and not larger than needed."""
        page = pixels(self.picture, 1e7)
        self.assertEqual(page.shape, (self.high, self.wide, 3) if WINDOWS else (1684, 1190, 3))
        self.assertGreater((page > 240).mean(), .9)
        small = pixels(self.picture, 500000)
        self.assertLessEqual(small.shape[0] * small.shape[1], 500000)
        self.assertGreater(small.shape[0] * small.shape[1], 480000)
        self.assertAlmostEqual(small.shape[0] / small.shape[1], self.high / self.wide, 2)
        # a camera that was turned says so in its files
        turned = b'Exif\0\0MM\0*\0\0\0\x08\0\x01\x01\x12\0\x03\0\0\0\x01\0\x06\0\0\0\0\0\0'
        rotated = pixels(b'\xff\xd8\xff\xe1' + struct.pack('>H', len(turned) + 2) + turned + self.picture[2:], 1e7)
        self.assertEqual(rotated.shape, (self.wide, self.high, 3))
        self.assertLess(np.abs(rotated.astype('f') - np.rot90(page, -1)).mean(), 3)
        # red, green, blue, and nothing at all, which is as white as the page
        colours = np.array([[255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 255], [9, 9, 9, 0]], 'u1').reshape(2, 2, 4).repeat(40, 0).repeat(40, 1)
        lines = b''.join(b'\0' + row.tobytes() for row in colours)
        part = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        png = b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', 80, 80, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(lines)) + part(b'IEND', b'')
        seen = pixels(png, 1e6)[20::40, 20::40].reshape(4, 3).astype(int)
        self.assertLess(np.abs(seen - [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]]).max(), 12, seen)
        with tempfile.TemporaryFile() as f:
            f.write(b'this is no picture')
            f.seek(0)
            r = subprocess.run([READER, '--pixels', '1000'], stdin=f, capture_output=True, timeout=60)
        self.assertNotEqual(r.stdout[:2], b'P6')

    @unittest.skipUnless(MAC, 'only macOS brings a reader for office files along')
    def test_office(self):
        page, = self.read('letter.docx', docx(LINES))
        self.assertEqual(page['text'].split('\n')[:3], LINES)
        page, = self.read('letter.rtf', b'{\\rtf1 One\\par Two}')
        self.assertEqual(page['text'].split('\n')[:2], ['One', 'Two'])

    def test_words(self):
        """The words that the dictionary of the system does not know, each with others that look like it. Not every system has one."""
        def ask(words, language='en'): return self.call(dict(language=language, words=words), '/read/words')
        self.assertIn(b'no dictionary', ask(['house'], 'zz')[1])
        for bad in dict(words=['a']), dict(language='en'), dict(language='../x', words=['a']), dict(language='-d', words=['a']), dict(language='en', words=['a\nb']), dict(language='en', words=[1]), dict(language='en', words='a'):
            self.assertEqual(self.call(bad, '/read/words')[0], 400, bad)
        self.assertEqual(self.call(method='GET', path='/read/words')[0], 405)
        status, text = ask(['house', 'hoouse', 'water', 'qxzzyt', "didn't"])
        if status == 400 and not MAC and not shutil.which('hunspell'):
            self.assertIn(b'no dictionary', text)
            self.skipTest('this system has no dictionary')
        self.assertEqual(status, 200, text)
        unknown = {w: others for w, *others in json.loads(text)['unknown']}
        self.assertEqual(sorted(unknown), ['hoouse', 'qxzzyt'])
        self.assertIn('house', unknown['hoouse'])
        self.assertEqual(json.loads(ask([])[1]), dict(unknown=[]))
        status, text = ask(['città', 'perché', 'quaratadue', "dell'acqua", 'però', "un'altra", "dell'aquua"], 'it')
        if status == 200: self.assertEqual([w[0] for w in json.loads(text)['unknown']], ['quaratadue', "dell'aquua"])
        else: self.assertIn(b'no dictionary', text)

    def test_wrong_files(self):
        for name, content in ('x.pdf', b'%PDF-1.4 nothing'), ('x.jpg', b'nothing'), ('x.docx', b'nothing'), ('x.pdf', b'\0' * 100), ('--help', b'x'), ('x.xyz', bytes(range(256))):
            self.assertIn('error', self.read(name, content)[-1], name)
        for cut in 700, 5000:
            self.read('x.jpg', self.picture[:cut])
        self.assertEqual(self.call(raw=b'x', path='/read')[0], 400)  # without a name
        self.assertEqual(self.call(method='GET', path='/read')[0], 405)
        file = pdf([LINES, LINES])
        status, picture = self.call(raw=file, path='/read/page', head={'X-Page': '2'})
        self.assertEqual((status, picture[:3]), (200, b'\xff\xd8\xff'))
        for page, why in (('3', b'no such page'), ('0', b'which page'), ('two', b'which page')):
            status, text = self.call(raw=file, path='/read/page', head={'X-Page': page})
            self.assertEqual(status, 400, page)
            self.assertIn(why, text)
        self.assertEqual(self.call(raw=b'x', path='/read/page', head={'X-Page': '1'})[0], 400)
        self.assertEqual(self.call(method='GET', path='/read/page')[0], 405)
        self.assertIn(b'413', self.raw(b'POST /read HTTP/1.1\r\nHost: localhost\r\nX-Name: x.pdf\r\nContent-Length: 300000000\r\n\r\n'))

    def test_hang_up(self):
        content = pdf([[]] * 300, self.scan)
        with socket.create_connection(('127.0.0.1', self.port), 5) as s:
            s.sendall(b'POST /read HTTP/1.1\r\nHost: localhost\r\nX-Name: x.pdf\r\nContent-Length: %d\r\n\r\n%b' % (len(content), content))
            self.assertIn(b'200 OK', s.recv(999))
        begin = time.time()
        self.assertEqual(len(self.read('x.pdf', pdf([LINES]))), 1)
        self.assertLess(time.time() - begin, 10)

    def test_key(self):
        p, port = self.start(ZERODRAM_KEY='secret')
        try:
            # Nobody has to send a large file to hear that the key is missing.
            with socket.create_connection(('127.0.0.1', port), 5) as s:
                s.sendall(b'POST /read HTTP/1.1\r\nHost: localhost\r\nX-Name: x.pdf\r\nContent-Length: 200000000\r\n\r\n')
                self.assertIn(b' 401 ', s.recv(999))
        finally:
            p.terminate()
            p.communicate(timeout=20)


if __name__ == '__main__':
    unittest.main()
