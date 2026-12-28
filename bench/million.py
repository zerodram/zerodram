"""One very long text and questions about it, one after the other in the same conversation.

    million.py OUT.jsonl MODEL TEXT QUESTION... [--memory MB] [--answer 200] [--every 65536] [--options=--power,auto] [--heat PROGRAM]

TEXT: a file with plain text, which comes before the first question. Prints and writes how long reading it took, for every so many tokens, and
for every question the seconds until the first word and the speed of the rest. What the server keeps of the conversation belongs into an empty
folder: ZERODRAM_CACHE. --heat: a program that prints the temperature of the hottest sensor of the chip, see power.py."""
import argparse
import hashlib
import http.client
import json
import time
from pathlib import Path

from common import PROGRAM, append, machine, output
from open import Server


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out')
    p.add_argument('model')
    p.add_argument('text')
    p.add_argument('questions', nargs='+')
    p.add_argument('--program')
    p.add_argument('--memory', type=int, default=0)
    p.add_argument('--answer', type=int, default=200)
    p.add_argument('--every', type=int, default=1 << 16)
    p.add_argument('--options', default='--power,auto')
    p.add_argument('--heat')
    o = p.parse_args()
    text, more = Path(o.text).read_text(), [x for x in o.options.split(',') if x]
    degrees = lambda: dict(degrees=float(output(o.heat).split()[0])) if o.heat else {}

    def tell(**line):
        print(json.dumps(line, ensure_ascii=False), flush=True)
        append(o.out, [line])

    s = Server(o.program, o.model, ['--memory', str(o.memory)] * (o.memory > 0) + more)
    try:
        tell(**machine(), program=output(o.program or PROGRAM, 'version'), file=Path(o.model).name, limit_mb=o.memory, options=more, letters=len(text),
             text_sha256=hashlib.sha256(text.encode()).hexdigest()[:16], **degrees())
        talk = [dict(role='user', content='Here is a text.\n\n' + text + '\n\n' + o.questions[0])]
        for i, question in enumerate(o.questions):
            if i:
                talk.append(dict(role='user', content=question))
            c = http.client.HTTPConnection('127.0.0.1', s.port, timeout=9000)
            body = dict(messages=talk, max_tokens=o.answer, temperature=0, reasoning_effort='none', stream=True, stream_options=dict(include_usage=True, include_progress=True))
            start = time.perf_counter()
            c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'})
            said, first, last, mark, usage = '', None, None, o.every, {}
            for line in c.getresponse():
                if not line.startswith(b'data: {'):
                    continue
                x, now = json.loads(line[6:]), time.perf_counter() - start
                if (at := x.get('progress')) and at['done'] >= mark:
                    if at['total'] - at['done'] > 1000 or not i:
                        tell(read=at['done'], of=at['total'], seconds=round(now, 1), **degrees())
                    mark = (at['done'] // o.every + 1) * o.every
                usage = x.get('usage') or usage
                if x.get('choices') and (part := x['choices'][0]['delta'].get('content')):
                    first, last, said = first or now, now, said + part
            c.close()
            n = usage['completion_tokens']
            tell(question=question, prompt=usage['prompt_tokens'], known=usage['prompt_tokens_details']['cached_tokens'], first_s=round(first, 2), tokens=n,
                 tokens_per_second=round((n - 1) / (last - first), 1), **degrees(), memory={k: v for k, v in s.health()['memory'].items() if k in ('process', 'process_peak', 'conversations', 'conversations_on_disk')}, answer=said)
            talk.append(dict(role='assistant', content=said))
    finally:
        s.close()


if __name__ == '__main__':
    main()
