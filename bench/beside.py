"""How fast the app answers while another program works beside it, and how long that one has to wait for its own memory.

    beside.py OUT.jsonl MODEL NAME=ZeroDRAM.app [NAME=ZeroDRAM.app ...] [--rounds 2] [--answers 5]

The questions go through the page of the open app, and beside it neighbour.cpp plays a browser with twelve tabs of 100 MB. The apps take
turns. MODEL is the name of a file in the folder of the app, and the models of the app stay as they are."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from answers import QUESTIONS
from common import append, machine, middle, turns

WORDS = 160
# Timers are slow in a page that nobody sees, messages are not.
PAGE = '''const c = new MessageChannel(); let wake = null; c.port1.onmessage = () => wake?.();
const soon = () => new Promise(f => { wake = f; c.port2.postMessage(0); }), pause = async ms => { for (const end = performance.now() + ms; performance.now() < end;) await soon(); };
const out = [], begin = performance.now(), seconds = () => (performance.now() - begin) / 1000, file = %s; let asked = false;
while (engine?.model?.file !== file && seconds() < 30) { if (!asked && engine && !engine.opening) { asked = true; change({model: file}); } await pause(100); }
await pause(3000);
for (const content of %s) {
  const at = seconds(), r = await (await call('/v1/chat/completions', {messages: [{role: 'user', content}], max_tokens: %d, seed: 1})).json(), e = await (await call('/engine')).json();
  out.push({at, use: r.zerodram, tokens: r.usage?.completion_tokens, held: e.memory.weights_held, error: r.error}); await pause(5000);
}
return JSON.stringify(out);'''


def answers(app, model, count, folder):
    page = PAGE % (json.dumps(model), json.dumps(QUESTIONS[:count]), WORDS)
    r = subprocess.run([str(Path(app) / 'Contents/MacOS/ZeroDRAM'), '--picture', folder + '/page.png', page], capture_output=True, text=True, timeout=400)
    if r.returncode:
        raise SystemExit(r.stderr[-2000:])
    out = []
    for x in json.loads(r.stdout):
        if not x['use']:
            raise SystemExit(str(x['error']))
        u = x['use']
        out.append(dict(at_s=round(x['at'], 1), tokens=x['tokens'], tokens_per_second=round(1e3 * (x['tokens'] - 1) / (u['total_ms'] - u['first_ms']), 1),
                        first_s=round(u['first_ms'] / 1e3, 2), read_mb=round(u['bytes_read'] / 1e6 / x['tokens']), held_gb=round(x['held'] / 1e9, 2)))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out')
    p.add_argument('model')
    p.add_argument('apps', nargs='+')
    p.add_argument('--rounds', type=int, default=2)
    p.add_argument('--answers', type=int, default=5)
    o = p.parse_args()
    if sys.platform != 'darwin':
        raise SystemExit('this is about the app for the Mac')
    apps = [x.split('=', 1) for x in o.apps]
    with tempfile.TemporaryDirectory() as folder:
        os.environ['ZERODRAM_CACHE'] = folder
        neighbour = folder + '/neighbour'
        subprocess.run(['c++', '-std=c++20', '-O2', str(Path(__file__).with_name('neighbour.cpp')), '-o', neighbour], check=True)
        got = {name: [] for name, _ in apps}
        for i in range(o.rounds):
            for name, app in turns(apps, i):
                beside = subprocess.Popen([neighbour, '0'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                time.sleep(4)
                rows = answers(app, o.model, o.answers, folder)
                other = json.loads(beside.communicate()[0])
                append(o.out, [dict(machine(), name=name, model=o.model, answers=rows, neighbour=other)])
                got[name] += rows
                print(name, {k: middle([r[k] for r in rows]) for k in ('tokens_per_second', 'first_s', 'read_mb')}, other, flush=True)
                time.sleep(60)  # to cool down
    for name, rows in got.items():
        print(name, {k: middle([r[k] for r in rows]) for k in ('tokens_per_second', 'first_s', 'read_mb')})


if __name__ == '__main__':
    main()
