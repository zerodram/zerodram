"""One long answer: how fast it is written while the computer gets warm.

    long.py OUT.jsonl NAME=MODEL[,MEMORY[,PROGRAM[,OPTION...]]] ... [--tokens 1500] [--rest 90] [--heat PROGRAM]

MEMORY: limit in MB, 0 for none. OPTION: of the program, like --power,auto. Every configuration begins after so many seconds of rest, with a
server of its own that has answered one short question. The server says how many tokens it has written and how much energy its threads have
used; the memory, the disk and the rest of the computer are not in it. --heat: a program that prints the temperature of the hottest sensor of
the chip, see power.py."""
import argparse
import http.client
import json
import subprocess
import threading
import time

from common import PROGRAM, append, fields, machine, output
from open import Server

QUESTION = 'Write a long story in several chapters about a lighthouse, its keeper and the people of the village. Take your time.'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out')
    p.add_argument('configs', nargs='+')
    p.add_argument('--tokens', type=int, default=1500)
    p.add_argument('--rest', type=float, default=90)
    p.add_argument('--every', type=float, default=10, help='seconds of one number')
    p.add_argument('--heat')
    o = p.parse_args()
    first = machine()
    for config in o.configs:
        name, rest = config.split('=', 1)
        path, memory, program, *more = fields(rest, '0', '')
        s = Server(program, path, ['--memory', memory] * (float(memory) > 0) + more)

        def look():
            c = http.client.HTTPConnection('127.0.0.1', s.port, timeout=60)
            c.request('GET', '/engine')
            work = json.loads(c.getresponse().read())['work']
            c.close()
            hot = float(output(o.heat).split()[0]) if o.heat else 0
            return time.perf_counter(), work['tokens'], work['millijoules'] / 1e3, hot

        try:
            s.ask('Hello', 0, 30)
            time.sleep(o.rest)
            seen, over = [look()], threading.Event()

            def watch():
                while not over.wait(1):
                    seen.append(look())

            t = threading.Thread(target=watch)
            t.start()
            text, tokens, start, span, counted = s.ask(QUESTION, 1, o.tokens)
            over.set()
            t.join()
            seen.append(look())
        finally:
            s.close()
        begin, parts = seen[0], []
        for x in seen[1:]:  # numbers for every ten seconds
            if x[0] - begin[0] >= o.every or x is seen[-1] and x[0] - begin[0] > o.every / 2:
                hot = [y[3] for y in seen if begin[0] < y[0] <= x[0]]
                parts.append(dict(at=round(x[0] - seen[0][0], 1), tokens_per_second=round((x[1] - begin[1]) / (x[0] - begin[0]), 2),
                                  watts=round((x[2] - begin[2]) / (x[0] - begin[0]), 2), degrees=round(sum(hot) / len(hot), 1)))
                begin = x
        line = dict(first, name=name, limit_mb=float(memory), options=more, program=output(program or PROGRAM, 'version'), rest_s=o.rest, tokens=tokens, letters=len(text),
                    first_ms=round(start * 1000), tokens_per_second=round((tokens - 1) / span, 2), joules_per_token=round((seen[-1][2] - seen[0][2]) / tokens, 4),
                    hottest=max(x[3] for x in seen), **{k: counted[k] for k in ('passes', 'guessed', 'right', 'experts_read') if k in counted}, parts=parts)
        append(o.out, [line])
        print({k: line[k] for k in ('name', 'options', 'tokens', 'tokens_per_second', 'joules_per_token', 'hottest')}, [x['tokens_per_second'] for x in parts], [x['degrees'] for x in parts], flush=True)


if __name__ == '__main__':
    main()
