"""The lines of rivals.py as a table for people: table.py RESULT.jsonl ..."""
import json
import sys


def gb(x):
    return '' if x is None else f'{x / 1e9:.1f} GB'


def main(files):
    for name in files:
        with open(name) as f:
            rows = [json.loads(x) for x in f]
        if not rows:
            continue
        m = rows[0]
        disk = f', the disk reads {m["disk"] / 1e6:.0f} MB/s at random places' if m.get('disk') else ''
        print(f'**{m["cpu"]}**, {m["threads"]} threads, {m["memory"] / 1e9:.1f} GB of memory{disk}. {m["system"]}\n')
        print('| | words/s | first word | first word of all | memory taken | of the program | read per word | |\n| --- | --- | --- | --- | --- | --- | --- | --- |')
        for r in rows:
            seconds = lambda k: f'{r[k]:.1f} s' if r.get(k) is not None else ''
            read = f'{r["read"] / r["tokens"] / 1e6:.0f} MB' if r.get('read') and r.get('tokens') else ''
            print(f'| {r["name"]} | {r["rate"]:.1f} ' if r.get('rate') else f'| {r["name"]} | ', f'| {seconds("first_s")} | {seconds("start_s")} | {gb(r.get("taken"))} | {gb(r.get("process"))} | {read} | '
                  f'{r.get("stopped", "")} |', sep='')
        print()
        print('\n'.join(f'- {r["name"]}: `{r["command"]}`' for r in rows), '\n')


if __name__ == '__main__':
    main(sys.argv[1:])
