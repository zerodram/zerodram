"""Several programs that run large models, on the same computer, with the same questions, and measured in the same way: from outside. Every one of them is a
server with the interface of OpenAI, the clock is that of this script, and what it says about memory comes from macOS and not from the program.

    rivals.py OUT.jsonl NAME='COMMAND ... {port} ...' ... [--file FILE ...] [--questions 8] [--words 150] [--pause 20] [--text FILE] [--heat PROGRAM]

    rivals.py out.jsonl 'llama.cpp=llama-server -m gpt-oss-20b-MXFP4.gguf --port {port}' \\
        'ZeroDRAM=zerodram serve gpt-oss-20b-MXFP4.gguf --port {port}' --file gpt-oss-20b-MXFP4.gguf

FILE: the weights. Before a program starts and after it has ended the system drops its copies of these files, so nobody gets them from the one before.
A command can begin with NAME=VALUE for its environment. The programs take turns if --rounds is more than 1. A server ends with this script,
whatever happens to it.

start_s: from the start of the program to the first word of its first answer. first_s: from a question to the first word of its answer, for the other
questions. rate: words (tokens) per second after the first one. The questions are chats of their own. After them comes, with --text, one about this text, and
another one in the same chat. The thoughts count as words, for all of them.

taken: how much more memory the computer has when the program has ended and the copies of the files are gone, so it does not matter in which way a program holds
them. process: what the system counts for the program at most, without its files. packed: so much memory of other programs the system had to compress or to
swap meanwhile. read, written: bytes from and to the disk, by the program. A program is stopped, and the line says why, if it makes the system swap more than
--swap GB, or if an answer has no first word after --most seconds. An answer that is not ready by then is cut off."""
import argparse
import http.client
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import threading
import time

from answers import QUESTIONS
from common import append, forget, machine, middle, output, turns, usage

ABOUT = 'Here is a text.\n\n{}\n\nWhat is it about? Answer in three sentences.'
MORE = 'Name the most important number in the text, and say what it means.'


def memory():
    """What the computer has of each kind, in bytes. stored: what programs have in the compressor and in the swap file, before it was packed."""
    v = {k.strip('" '): int(n) for k, n in re.findall(r'^(.+?):\s+(\d+)\.$', output('vm_stat'), re.M)}
    page = os.sysconf('SC_PAGE_SIZE')
    names = dict(free='Pages free', ready='Pages speculative', wired='Pages wired down', anonymous='Anonymous pages', files='File-backed pages',
                 stored='Pages stored in compressor', packed='Pages occupied by compressor')
    v = {k: page * v[n] for k, n in names.items()}
    return dict(v, swap=round(float(re.search(r'used = ([\d.]+)M', output('sysctl', '-n', 'vm.swapusage'))[1]) * 1048576))


def held(m):
    return m['wired'] + m['anonymous'] + m['stored'] + m['files']


class Rival:
    """A program with all that it starts."""

    def __init__(self, command, log):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]
        words = shlex.split(command.replace('{port}', str(self.port)))
        more = {}
        while words and re.fullmatch(r'[A-Z_0-9]+=.*', words[0]):
            k, more[k] = words.pop(0).split('=', 1)
        # The shell ends with the program, and ends it when the pipe closes, so also when this script is killed.
        guard = 'exec 3<&0; "$@" 3<&- & p=$!; (read x <&3; kill $p) & q=$!; exec 3<&-; wait $p; kill $q'
        self.start, self.why, self.log = time.perf_counter(), None, open(log, 'ab') if log else subprocess.DEVNULL
        self.shell = subprocess.Popen(['/bin/sh', '-c', guard, 'sh', *words], stdin=subprocess.PIPE, stdout=self.log, stderr=self.log, env={**os.environ, **more},
                                      start_new_session=True)
        self.ended = threading.Event()

    def watch(self, most):
        """Stops the program before the system swaps much."""
        first = memory()['swap']
        while not self.ended.wait(.5):
            if memory()['swap'] > first + most * 1e9:
                self.why = f'the system had to swap more than {most:g} GB'
                return self.kill()

    def family(self):
        parent = {}
        for line in output('ps', '-axo', 'pid=,ppid=').splitlines():
            a, b = map(int, line.split())
            parent[a] = b
        found, new = [], [self.shell.pid]
        while new:
            new = [a for a, b in parent.items() if b in new]
            found += new
        return found

    def used(self):
        """Peak memory, and bytes read and written, of all its processes."""
        out = dict(process=0, read=0, written=0)
        for pid in self.family():
            u = usage(pid)
            out = dict(process=out['process'] + u['peak'], read=out['read'] + u['disk_read'], written=out['written'] + u['disk_written'])
        return out

    def ready(self, most):
        while time.perf_counter() - self.start < most:
            if self.why or self.shell.poll() is not None:
                raise RuntimeError(self.why or 'the program ended')
            try:
                c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
                c.request('GET', '/v1/models')
                if c.getresponse().status == 200:
                    return
            except OSError:
                pass
            time.sleep(.05)
        raise RuntimeError(f'not ready after {most:g} s')

    def ask(self, messages, words, seed, most, more):
        """Text, words, seconds to the first one and from there to the last one."""
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=most)
        body = dict(messages=messages, max_tokens=words, seed=seed, temperature=.6, top_p=.95, stream=True, stream_options=dict(include_usage=True), **more)
        start, first, last, pieces, counted, text = time.perf_counter(), None, None, 0, None, ''
        try:
            c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'})
            r = c.getresponse()
            if r.status != 200:
                raise RuntimeError(self.why or f'answer {r.status}: {r.read(200)}')
            for line in r:
                if not line.startswith(b'data: {'):
                    continue
                x = json.loads(line[6:])
                if x.get('usage'):
                    counted = x['usage'].get('completion_tokens') or counted
                for choice in x.get('choices') or []:
                    d = choice.get('delta') or {}
                    part = d.get('content') or d.get('reasoning_content') or d.get('reasoning') or d.get('thinking')
                    if part:
                        last = time.perf_counter()
                        first, pieces, text = first or last, pieces + 1, text + (d.get('content') or '')
                if time.perf_counter() - start > most:
                    counted = None
                    break
        except (OSError, http.client.HTTPException) as e:
            if not first:
                raise RuntimeError(self.why or f'no word after {time.perf_counter() - start:.0f} s') from e
        finally:
            c.close()
        if not first:
            raise RuntimeError(self.why or 'an answer without words')
        return text, counted or pieces, first - start, last - first

    def kill(self):
        for pid in self.family()[::-1]:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def close(self):
        self.ended.set()
        family = self.family()
        self.shell.stdin.close()
        try:
            self.shell.wait(20)
        except subprocess.TimeoutExpired:
            self.kill()
            self.shell.wait()
        for pid in set(family) & set(self.family()):
            os.kill(pid, signal.SIGKILL)


def wait(o):
    """Until the chip is cool, if somebody can say how warm it is."""
    time.sleep(o.pause)
    while o.heat and float(output(o.heat).split()[0]) > o.cool:
        time.sleep(2)


def measure(name, command, o, first):
    more = json.loads(o.more)
    for f in o.file:
        forget(f)
    wait(o)
    before, warm = memory(), o.heat and float(output(o.heat).split()[0])
    line = dict(first, name=name, command=re.sub(r'\S*/(?=[^/\s]+)', '', command), at=time.strftime('%H:%M'), before=before, **{'heat_before': warm} if o.heat else {})
    r = Rival(command, o.log)
    threading.Thread(target=r.watch, args=(o.swap,), daemon=True).start()
    rows, chat, stopped, used, full = [], [], None, None, None
    try:
        r.ready(o.most)
        line['ready_s'] = round(time.perf_counter() - r.start, 2)
        for i, q in enumerate(QUESTIONS[:o.questions]):
            if i:
                wait(o)
            rows.append(r.ask([dict(role='user', content=q)], o.words, i, o.most, more))
            if not i:
                line['start_s'] = round(time.perf_counter() - r.start - rows[0][3], 2)
            used, full = r.used(), memory()
            print(f'   {name}: first word {rows[-1][2]:.2f} s, {(rows[-1][1] - 1) / max(rows[-1][3], 1e-9):.1f} words/s', flush=True)
        if o.text:
            with open(o.text) as f:
                talk = [dict(role='user', content=ABOUT.format(f.read()))]
            for q in None, MORE:
                wait(o)
                talk += [dict(role='assistant', content=chat[-1][0] or 'It is a text.'), dict(role='user', content=q)] if q else []
                chat.append(r.ask(talk, o.words, 99, o.most, more))
                used, full = r.used(), memory()
                print(f'   {name}: text, first word {chat[-1][2]:.2f} s, {(chat[-1][1] - 1) / max(chat[-1][3], 1e-9):.1f} words/s', flush=True)
    except RuntimeError as e:
        stopped = str(e)
    finally:
        r.close()
    time.sleep(2)
    for f in o.file:
        forget(f)
    after = memory()
    rates = [(n - 1) / t for _, n, _, t in rows if t > 0]
    if rows:
        line.update(answers=len(rows), tokens=sum(x[1] for x in rows), rate=middle(rates), rates=[round(x, 2) for x in rates], first_all=[round(x[2], 2) for x in rows])
        if len(rows) > 1:
            line['first_s'] = middle([x[2] for x in rows[1:]])
    if chat:
        line.update(text_first_s=[round(x[2], 2) for x in chat], text_rates=[round((x[1] - 1) / x[3], 2) for x in chat if x[3] > 0])
    if used:
        line.update(used, taken=held(full) - held(after))
    line.update(packed=after['stored'] - before['stored'], swapped=after['swap'] - before['swap'], after=after, **{'stopped': stopped} if stopped else {})
    if o.heat:
        line['heat_after'] = float(output(o.heat).split()[0])
    append(o.out, [line])
    shown = ('name', 'start_s', 'first_s', 'rate', 'text_first_s', 'taken', 'process', 'packed', 'swapped', 'read', 'written', 'stopped')
    print({k: line[k] for k in shown if line.get(k) is not None}, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out')
    p.add_argument('programs', nargs='+')
    p.add_argument('--file', action='append', default=[])
    p.add_argument('--questions', type=int, default=len(QUESTIONS))
    p.add_argument('--words', type=int, default=150, help='tokens of an answer')
    p.add_argument('--rounds', type=int, default=1)
    p.add_argument('--pause', type=float, default=20, help='seconds before every question')
    p.add_argument('--text', help='a text file for a long question')
    p.add_argument('--most', type=float, default=180, help='seconds for an answer')
    p.add_argument('--swap', type=float, default=3)
    p.add_argument('--more', default='{"reasoning_effort": "low"}', help='for the body of every question')
    p.add_argument('--heat', help='a program that prints the temperature of the chip first, such as heat.m')
    p.add_argument('--cool', type=float, default=45, help='degrees that a question waits for')
    p.add_argument('--log', help='what the programs print')
    o = p.parse_args()
    first = dict(machine(), questions=o.questions, words=o.words, pause_s=o.pause, more=o.more)
    for i in range(o.rounds):
        for x in turns(o.programs, i):
            measure(*x.split('=', 1), o, first)


if __name__ == '__main__':
    main()
