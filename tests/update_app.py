"""The app as somebody has it gets a newer version and starts again: python update_app.py ZeroDRAM.app, or on Windows the folder of the
package. It opens windows, so it is for a computer where nobody works. The app for the Mac has another name for the system meanwhile, and
so neither the chats nor the settings of a real one."""
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from newer import MAC, OWN, Site, number, offer, start

bad = 0


def check(good, text):
    global bad
    print('ok    ' if good else 'WRONG ', text, flush=True)
    bad += not good


def after(seconds, f):
    """How long until it is so. Below zero: it never was."""
    begin = time.time()
    while time.time() - begin < seconds:
        try:
            if f():
                return round(time.time() - begin, 1)
        except (OSError, ValueError):
            pass
        time.sleep(.2)
    return -1


def out(*words):
    return subprocess.run([str(w) for w in words], capture_output=True, text=True).stdout.strip()


def ask(path, what=None):
    r = urllib.request.Request('http://127.0.0.1:47381' + path, what and json.dumps(what).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=60) as a:
        return json.load(a)


def mac(app, at, address):
    name = 'io.github.zerodram.trial'
    sign = ['codesign', '--force', '--options', 'runtime', '--sign', '-']
    for folder, version in (at / 'here', None), (at / 'made', '9.9.9'):
        folder.mkdir()
        subprocess.run(['ditto', app, folder / 'ZeroDRAM.app'], check=True)
        inside = folder / 'ZeroDRAM.app' / 'Contents'
        about = plistlib.loads((inside / 'Info.plist').read_bytes())
        about['CFBundleIdentifier'] = name
        (inside / 'Info.plist').write_bytes(plistlib.dumps(about))
        if version:
            number(inside / 'Helpers' / 'zerodram', version)
            subprocess.run([*sign, '--preserve-metadata=entitlements', inside / 'Helpers' / 'zerodram'], check=True, capture_output=True)
        subprocess.run([*sign, inside.parent], check=True, capture_output=True)
    offer(at / 'made' / 'ZeroDRAM.app', '9.9.9')
    app, said = at / 'here' / 'ZeroDRAM.app', at / 'said.txt'
    said.touch()
    script = "await lookup(); const seen = $('release').innerText; await upgrade(); return JSON.stringify([seen, release, $('release').innerText])"
    # As from the Finder, so that the system judges what the app does, and not who has started this script
    subprocess.run(['open', '-n', '--env', f'ZERODRAM_FROM={address}', '--stdout', said, '--stderr', said, app, '--args', '--picture', at / 'picture.png', script], check=True)
    program = app / 'Contents' / 'Helpers' / 'zerodram'
    t = after(60, lambda: out(program, 'version') == 'zerodram 9.9.9')
    check(t >= 0, f'the new version is in its place after {t} s: {out(program, "version")}. {said.read_text()[:600]}')
    own = str(app).removeprefix('/private') + '/Contents/'  # an app knows its place without this
    runs = lambda: [x for x in out('ps', '-axo', 'pid,command').splitlines() if own in x and 'picture' not in x and '/bin/sh' not in x]
    t = after(60, lambda: any('serve --tied' in x for x in runs()) and any('MacOS/ZeroDRAM' in x for x in runs()))
    check(t >= 0, f'and starts by itself after {t} s: {runs()}')
    t = after(30, lambda: not (at / 'here' / '.zerodram-update').exists())
    check(t >= 0, 'nothing of the old one is left')
    check(subprocess.run(['codesign', '--verify', '--deep', '--strict', app]).returncode == 0, 'its signature is whole')
    for x in runs():
        try:
            os.kill(int(x.split()[0]), 15)
        except ProcessLookupError:  # a helper that has ended meanwhile, as the app ends its own
            pass
    check(after(20, lambda: not runs()) >= 0, 'it ends')
    out('defaults', 'delete', name)


def windows(folder, at, address):
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32

    def chats():
        """The windows of the chat."""
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(w, _):
            kind, title = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(300)
            user.GetClassNameW(w, kind, 300)
            user.GetWindowTextW(w, title, 300)
            if user.IsWindowVisible(w) and kind.value == 'Chrome_WidgetWin_1' and title.value.endswith('ZeroDRAM'):
                found.append(w)
            return True
        user.EnumWindows(each, 0)
        return found

    here = at / 'José è qui' / 'ZeroDRAM'  # names of people have such letters
    for to, version in (here, None), (at / 'made' / 'ZeroDRAM', '9.9.9'):
        shutil.copytree(folder, to)
        if version:
            for f in to.rglob('*.exe'):
                if OWN.encode() in f.read_bytes():
                    number(f, version)
            (to / 'NOTICE').write_text('new')
    (here / 'mine.txt').write_text('mine')
    offer(at / 'made' / 'ZeroDRAM', '9.9.9')
    # The folder with the settings of the page is a new one, too: otherwise it may have looked today
    subprocess.Popen([here / 'ZeroDRAM.exe'], env=dict(os.environ, ZERODRAM_FROM=address, ZERODRAM_FOLDER=str(at / 'models'), LOCALAPPDATA=str(at / 'local')))
    t = after(90, lambda: chats() and ask('/engine')['version'] == OWN)
    check(t >= 0, f'the window is there after {t} s')
    old = chats()
    t = after(30, lambda: ask('/update')['newer'])
    check(t >= 0, f'the page has asked by itself after {t} s')
    print(ask('/update', {'do': 'look'}))
    ask('/update', {'do': 'load'})
    t = after(120, lambda: ask('/update')['state'] != 'loading')
    now = ask('/update')
    check(now['state'] == 'ready', f'the new version has arrived, unpacked, and runs after {t} s: {now}')
    placed = ask('/update', {'do': 'place'})
    check(placed['state'] == 'placed' and placed['again'], str(placed))
    t = after(60, lambda: ask('/engine')['version'] == '9.9.9')
    check(t >= 0, f'the new version answers after {t} s')
    t = after(60, lambda: chats())
    check(t >= 0 and len(chats()) == 1 and chats() != old, f'and has one window, {t} s later: {old} {chats()}')
    check(out(here / 'terminal' / 'zerodram.exe', 'version') == 'zerodram 9.9.9', 'the program for the terminal is the new one, too')
    check((here / 'NOTICE').read_text() == 'new' and (here / 'mine.txt').read_text() == 'mine', 'so are the other files, and those of somebody else are still there')
    check(after(20, lambda: not (here / '.zerodram-update').exists()) >= 0, 'nothing of the old one is left: ' + str([str(f) for f in (here / '.zerodram-update').rglob('*')]))
    check(len(out('tasklist', '/fi', 'imagename eq ZeroDRAM.exe', '/fo', 'csv', '/nh').splitlines()) == 1, 'one program runs')
    for w in chats():
        user.PostMessageW(w, 16, 0, 0)
    check(after(30, lambda: 'ZeroDRAM.exe' not in out('tasklist')) >= 0, 'and ends with its window')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(**({} if MAC else {'ignore_cleanup_errors': True})) as box:
        site, address = start()
        (mac if MAC else windows)(Path(sys.argv[1]).resolve(), Path(box).resolve(), address)
    print({a for _, a in Site.asked})
    sys.exit(bad)
