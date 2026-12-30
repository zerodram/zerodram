"""Several programs that run large models, on the same computer, with the same questions, and measured in the same way: from outside. Every one of them is a
server with the interface of OpenAI, the clock is that of this script, and what it says about memory comes from the system and not from the program. For macOS,
Linux and Windows.

    rivals.py OUT.jsonl NAME='COMMAND ... {port} ...' ... [--file FILE ...] [--questions 8] [--ask QUESTION] [--words 150] [--pause 20] [--text FILE] [--heat PROGRAM]

    rivals.py out.jsonl 'llama.cpp=llama-server -m gpt-oss-20b-MXFP4.gguf --port {port}' \\
        'ZeroDRAM=zerodram serve gpt-oss-20b-MXFP4.gguf --port {port}' --file gpt-oss-20b-MXFP4.gguf

FILE: the weights. Before a program starts and after it has ended the system drops its copies of these files, so nobody gets them from the one before.
A command can begin with NAME=VALUE for its environment. The programs take turns if --rounds is more than 1. A server ends with this script,
whatever happens to it.

start_s: from the start of the program to the first word of its first answer. first_s: from a question to the first word of its answer, for the other
questions. rate: words (tokens) per second after the first one. The questions are chats of their own. After them comes, with --text, one about this text, and
another one in the same chat. The thoughts count as words, for all of them.

taken: how much more memory the computer has when the program has ended and the copies of the files are gone, so it does not matter in which way a program holds
them. most: the same for the moment in which it was the most, of two looks a second. process: what the system counts for the program at most, without its
files. uncounted: so many answers came from a server that does not say how many words they have, and their pieces were counted instead. packed: so much
memory of other programs the system had to compress or to swap meanwhile. read, written: bytes from and to the disk, by the program. Windows does not count
what is read by touching a mapped file. disk: how many bytes per second come from random places of the first FILE, before all programs. A program is stopped,
and the line says why, if it makes the system swap more than --swap GB, or if an answer has no first word after --most seconds. An answer that is not ready
by then is cut off."""
import argparse
import http.client
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time

import system
from answers import QUESTIONS
from common import append, forget, machine, middle, output, turns
from system import memory

ABOUT = 'Here is a text.\n\n{}\n\nWhat is it about? Answer in three sentences.'
MORE = 'Name the most important number in the text, and say what it means.'


class Rival:
    """A program with all that it starts."""

    def __init__(self, command, log):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]
        words = shlex.split(command.replace('{port}', str(self.port)).replace('\\', '/' if system.WINDOWS else '\\'))
        more = {}
        while words and re.fullmatch(r'[A-Z_0-9]+=.*', words[0]):
            k, more[k] = words.pop(0).split('=', 1)
        # The shell ends with the program, and ends it when the pipe closes, so also when this script is killed.
        guard = 'exec 3<&0; "$@" 3<&- & p=$!; (read x <&3; kill $p) & q=$!; exec 3<&-; wait $p; kill $q'
        self.start, self.why, self.log = time.perf_counter(), None, open(log, 'ab') if log else subprocess.DEVNULL
        first, how = (['/bin/sh', '-c', guard, 'sh'], dict(start_new_session=True)) if not system.WINDOWS else ([], dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP))
        self.shell = subprocess.Popen([*first, *words], stdin=subprocess.PIPE, stdout=self.log, stderr=self.log, env={**os.environ, **more}, **how)
        self.ended, self.known, self.peak, self.taken, self.uncounted = threading.Event(), [], 0, 0, 0

    def watch(self, most):
        """Stops the program before the system swaps much."""
        first = memory()['swap']
        while not self.ended.wait(.5):
            if sys.platform == 'linux':  # only there the system does not remember it
                self.peak = max(self.peak, sum(system.counted(p)['process'] for p in self.known))
            now = memory()
            self.taken = max(self.taken, now['taken'])
            if now['swap'] > first + most * 1e9:
                self.why = f'the system had to swap more than {most:g} GB'
                return self.kill()

    def family(self):
        parent, new = system.parents(), [self.shell.pid]
        found = new if system.WINDOWS else []
        while new:
            new = [a for a, b in parent.items() if b in new and a not in found]
            found = found + new
        self.known = found
        return found

    def used(self):
        """Peak memory, and bytes read and written, of all its processes."""
        all_ = [system.counted(pid) for pid in self.family()]
        out = {k: sum(x[k] for x in all_) for k in ('process', 'read', 'written')}
        return dict(out, process=max(out['process'], self.peak))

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
        self.uncounted += not counted
        return text, counted or pieces, first - start, last - first

    def kill(self):
        for pid in self.family()[::-1]:
            try:
                os.kill(pid, 9)
            except OSError:  # it has ended
                pass

    def close(self):
        self.ended.set()
        family = self.family()
        self.shell.stdin.close()
        if system.WINDOWS and self.shell.poll() is None:
            self.shell.send_signal(signal.CTRL_BREAK_EVENT)
        try:
            self.shell.wait(20)
        except subprocess.TimeoutExpired:
            self.kill()
            self.shell.wait()
        if set(family) & set(self.family()):
            self.kill()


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
        for i, q in enumerate(o.ask or QUESTIONS[:o.questions]):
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
        line.update(used, taken=full['taken'] - after['taken'], most=max(r.taken, full['taken']) - after['taken'])
    if r.uncounted:
        line['uncounted'] = r.uncounted
    line.update(packed=after['stored'] - before['stored'], swapped=after['swap'] - before['swap'], after=after, **{'stopped': stopped} if stopped else {})
    if o.heat:
        line['heat_after'] = float(output(o.heat).split()[0])
    append(o.out, [line])
    shown = ('name', 'start_s', 'first_s', 'rate', 'text_first_s', 'taken', 'most', 'uncounted', 'process', 'packed', 'swapped', 'read', 'written', 'stopped')
    print({k: line[k] for k in shown if line.get(k) is not None}, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out')
    p.add_argument('programs', nargs='+')
    p.add_argument('--file', action='append', default=[])
    p.add_argument('--questions', type=int, default=len(QUESTIONS))
    p.add_argument('--ask', action='append', help='a question of your own in place of the usual ones, such as one with a long answer')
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
    first = dict(machine(), questions=len(o.ask or QUESTIONS[:o.questions]), words=o.words, pause_s=o.pause, more=o.more, **{'disk': system.disk(o.file[0])} if o.file else {})
    for i in range(o.rounds):
        for x in turns(o.programs, i):
            measure(*x.split('=', 1), o, first)


if __name__ == '__main__':
    main()
