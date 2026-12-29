"""What a large model costs the other programs of a Mac, and how soon the next model answers.

    others.py OUT.jsonl MODEL NEXT NAME=PROGRAM [NAME=PROGRAM ...] [--rounds 3] [--only change,end,pause,again]

change: a server answers with MODEL and then opens NEXT, of which nothing is in memory. 4 seconds later it gets a question.
end: a server answers with MODEL and ends. Then another program takes 4 GB at once.
pause: a server answers with MODEL. 10 seconds later another program takes 3 GB within 4 seconds and ends, then comes the next question.
again: a server answers with MODEL and ends. Another one opens the same file at once, and gets a question after 2 seconds.
packed: what the system has packed in between, and unpacked: what programs needed again, in GB for the whole computer. The programs take
turns. The models are fresh clones, and beside them lie the small files that belong to them."""
import argparse
import http.client
import json
import mmap
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from answers import QUESTIONS
from common import append, machine, middle, output, turns, version
from open import Server

KINDS = 'change', 'end', 'pause', 'again'
ANSWER = 150


def take(size, seconds):
    """Another program that needs memory: it writes numbers that cannot be packed, evenly in so many seconds."""
    block, room = os.urandom(1 << 24), mmap.mmap(-1, size)
    start = time.perf_counter()
    for at in range(0, size - len(block) + 1, len(block)):
        room[at:at + len(block)] = block
        time.sleep(max(0, start + seconds * at / size - time.perf_counter()))


def packed():
    text = output('vm_stat')
    page = int(re.search(r'page size of (\d+)', text)[1])
    return [page * int(re.search(rf'\n{k}:\s+(\d+)', text)[1]) / 1e9 for k in ('Compressions', 'Decompressions')]


def clone(model, folder):
    for ending in '.zdram', '.scout', '.sieve', '.eyes':
        if (file := model.with_suffix(ending)).exists():
            subprocess.run(['cp', '-c', file.resolve(), folder / file.name], check=True)
    return folder / model.name


def measure(kind, program, model, following):
    with tempfile.TemporaryDirectory(dir=model.parent) as name:
        folder = Path(name)
        path = clone(model, folder)
        server = Server(program, str(path), ['--power', 'auto'])
        try:
            time.sleep(5)
            server.ask(QUESTIONS[0], 0, ANSWER)
            if kind == 'change':
                clone(following, folder)
                before = packed()
                c = http.client.HTTPConnection('127.0.0.1', server.port, timeout=100)
                start = time.perf_counter()
                c.request('POST', '/engine', json.dumps(dict(model=following.name)), {'Content-Type': 'application/json'})
                if (r := c.getresponse()).status != 200:
                    raise SystemExit(r.read().decode())
                out = dict(open_s=time.perf_counter() - start)
                time.sleep(4)
            elif kind == 'pause':
                time.sleep(10)
                before, out = packed(), {}
                subprocess.run([sys.executable, __file__, '--take', '3e9', '4'], check=True)
            elif kind == 'again':
                before, start = packed(), time.perf_counter()
                server.close()
                server = Server(program, str(path), ['--power', 'auto'])
                out = dict(open_s=time.perf_counter() - start)
                time.sleep(2)
            else:
                server.close()
                time.sleep(1)
                before, out = packed(), {}
                subprocess.run([sys.executable, __file__, '--take', '4e9', '0'], check=True)
            if kind != 'end':
                _, n, first, rest, _ = server.ask(QUESTIONS[1], 1, ANSWER)
                out.update(first_s=first, tokens_per_second=(n - 1) / rest, answer_s=first + rest)
            after = packed()
            return dict(out, packed_gb=after[0] - before[0], unpacked_gb=after[1] - before[1])
        finally:
            server.close()


def main():
    if sys.argv[1:2] == ['--take']:
        return take(int(float(sys.argv[2])), float(sys.argv[3]))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out')
    p.add_argument('model', type=Path)
    p.add_argument('next', type=Path)
    p.add_argument('programs', nargs='+')
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--only', default=','.join(KINDS))
    o = p.parse_args()
    if sys.platform != 'darwin':
        raise SystemExit('this is about macOS')
    about, programs = machine(), [x.split('=', 1) for x in o.programs]
    with tempfile.TemporaryDirectory() as cache:
        os.environ['ZERODRAM_CACHE'] = cache
        for kind in o.only.split(','):
            rows = {name: [] for name, _ in programs}
            for i in range(o.rounds):
                for name, program in turns(programs, i):
                    rows[name].append(measure(kind, program, o.model, o.next))
                    print(kind, name, {k: round(v, 2) for k, v in rows[name][-1].items()}, flush=True)
            append(o.out, [dict(about, kind=kind, name=name, program=version(program), model=o.model.stem, next=o.next.stem if kind == 'change' else None,
                                **{k: middle([r[k] for r in rows[name]]) for k in rows[name][0]},
                                **{k + '_all': [round(r[k], 3) for r in rows[name]] for k in rows[name][0]}) for name, program in programs])


if __name__ == '__main__':
    main()
