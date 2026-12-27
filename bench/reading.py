"""How long a model needs to read a text that is new to it, with the neural engine of a Mac and without.

    reading.py OUT.jsonl MODEL [--tokens 4096 16384 26600 65536] [--ways neural:auto neural:full processor:auto] [--memory 8590]
               [--heat PROGRAM] [--begin 50] [--energy 26600]

The text: the documents and then the sources of this repository. --heat: see power.py. With it every row begins when the chip has cooled
down to --begin degrees Celsius. --energy: for rows with so many tokens also the energy of the whole computer, without what it takes at rest.
macOS changes these counters once a minute, so that takes three minutes longer."""
import argparse
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import zerodram as zd
from common import append, machine, output, usage

ROOT = Path(__file__).resolve().parents[1]
DISK, NEURAL, HOT = 8, 64, 85


def repository():
    names = output('git', '-C', str(ROOT), 'ls-files').split()
    names = [n for n in names if n.endswith('.md')] + [n for n in names if n.startswith(('src/', 'tests/', 'python/')) and n.endswith(('.cpp', '.hpp', '.mm', '.py'))]
    return '\n\n'.join(f'## {n}\n\n{(ROOT / n).read_text(encoding="utf-8")}' for n in names)


def counted():
    """What the power supply has given to the computer, and the number of measurements, after the next change."""
    def look():
        s = output('ioreg', '-rn', 'AppleSmartBattery')
        return [int(re.search(f'"{k}"=(\\d+)', s).group(1)) for k in ('AccumulatedSystemLoad', 'SystemLoadAccumulatorCount')]
    old = look()
    while look() == old:
        time.sleep(.5)
    return look()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out')
    p.add_argument('model')
    p.add_argument('--tokens', type=int, nargs='+', default=[4096, 16384, 26600, 65536])
    p.add_argument('--ways', nargs='+', default=['neural:auto', 'neural:full', 'processor:auto'])
    p.add_argument('--memory', type=float, default=8590, help='limit in MB')
    p.add_argument('--heat')
    p.add_argument('--begin', type=float, default=50)
    p.add_argument('--energy', type=int, default=0)
    o = p.parse_args()
    heat = lambda: float(subprocess.run([o.heat], capture_output=True, text=True).stdout.split()[0])
    append(o.out, [{**machine(), 'model': Path(o.model).name, 'memory': o.memory}])
    text = repository()
    for way, mode in (w.split(':') for w in o.ways):
        with zd.Model(o.model, None, DISK | (NEURAL if way == 'neural' else 0), int(o.memory * 1e6)) as m:
            ids = m.encode(text)
            assert len(ids) >= max(o.tokens), len(ids)
            with m.session(600) as s:
                s.append(ids[:512])  # everything is open
            for n in o.tokens:
                row, seen, over = dict(way=way, mode=mode, tokens=n), [], threading.Event()
                if o.heat:
                    start = time.time()
                    while heat() > o.begin and time.time() - start < 600:
                        time.sleep(5)

                def watch():
                    while not over.wait(1.5):
                        seen.append(heat())
                        if seen[-1] > HOT:
                            os._exit(3)
                if n == o.energy:
                    a, b = counted(), counted()
                    rest, a = (b[0] - a[0]) / (b[1] - a[1]), b
                thread = threading.Thread(target=watch)
                if o.heat:
                    seen.append(heat())
                    thread.start()
                zd.power(mode)
                with m.session(n + 8) as s:
                    before, cores, start = m.stats()['neural'], usage(os.getpid())['energy_mj'], time.perf_counter()
                    s.append(ids[:n])
                    row |= dict(seconds=round(time.perf_counter() - start, 2), helped=m.stats()['neural'] - before,
                                cores_joule=round((usage(os.getpid())['energy_mj'] - cores) / 1e3))
                zd.power('auto')
                over.set()
                if o.heat:
                    thread.join()
                    row |= dict(begin=seen[0], hottest=max(seen))
                if n == o.energy:
                    b = counted()
                    row |= dict(joule=round((b[0] - a[0] - rest * (b[1] - a[1])) / 1e3), rest_watt=round(rest / 1e3, 2))
                append(o.out, [row])
                print(row, flush=True)


if __name__ == '__main__':
    main()
