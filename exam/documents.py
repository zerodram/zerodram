"""Documents about a subject, written in several ways: does a text repeat itself, does it end, how long is it?

    documents.py SERVER WISHES.json OUT.jsonl [--part I/N] [--seeds 1,2,3] [--ways now,words,plan,chapters]

WISHES.json: [{q, make, order, way, messages}], the requests of the chat page. Every answer becomes a line of OUT.jsonl."""
import argparse
import concurrent.futures
import json
import re
import time
import urllib.request

WORDS = ('the document itself, complete, in Markdown: its title with #, its sections with ##, and lists, tables or formulas where they help. Decide first which sections the subject needs. '
         'Every section tells something that no other one tells, and when the last one is written the document is finished: nothing is told twice')
OLD = ('the document itself, complete, in Markdown: its title with #, its sections with ##, and lists, tables or formulas where they help. It can be as long as it needs to be, nothing limits your answer')
PLAN = ('First make only the plan for this document, in the language of the user: in the first line its title, then 5 to 8 sections in the order in which they follow, each on a line of its own:\n\n'
        'title of the section | what it tells, in 10 to 25 words, with the facts, names and numbers that belong to it and to no other section\n\nNo numbers, no other words.')
WHOLE = ('the document itself, complete, in Markdown: its title with #, its sections with ##, and lists, tables or formulas where they help. This is its plan:\n\n{0}\n\n'
         'Write all of these sections, in this order, each with 100 to 250 words. Nothing is told twice, and after the last one the document is finished')
LONG = ('This will be a document of about 1500 words. First make only the plan for it, in the language of the user: in the first line its title, then 5 to 7 chapters in the order in which they follow, each on a '
        'line of its own:\n\ntitle of the chapter | what it tells, in 15 to 30 words, with the facts, names and questions that belong to it and to no other chapter\n\nNo numbers, no other words.')
FIRST = 'It becomes a document, "{0}", in Markdown, and several authors write its chapters at the same time. This is its plan:\n\n{1}\n\n'
TASK = ('Write only the chapter "{0}" now. Its title is there already, so begin with its text: {1} words in whole paragraphs, one behind the other, as in a good textbook, with reasons, examples and numbers. '
        'A list, a table, a formula or a program only where nothing else would do. {2} What belongs to another chapter is told there, so here it gets half a sentence at most. No words to the user, and no summary at the end.')
OPENS, GOES, CLOSES = ('This is the first chapter: it opens the document.', 'The readers come from the chapter before it, so begin in the middle of things, without an introduction to the whole subject.',
                       'This is the last chapter: it closes the document.')


def ask(server, way, messages, seed, most=6000):
    body = {**way, 'messages': messages, 'seed': seed, 'max_tokens': most}
    for try_ in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(server + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=5000)
            j = json.load(r)
            break
        except OSError:
            if try_ == 3:
                raise
            time.sleep(5)
    c = j['choices'][0]
    return c['message']['content'] or '', c['finish_reason'], {**j['usage'], **j.get('zerodram', {})}


def planned(s):
    lines = [re.sub(r'^(?:[-*•]\s+|#{1,6}\s*|\d{1,2}[.)]\s+)+', '', l.strip()).replace('**', '').strip() for l in re.sub(r'(?m)^```.*$', '', s).split('\n')]
    lines = [l for l in lines if l and not re.fullmatch(r'[\s|:-]+', l)]
    at = max(next((i for i, l in enumerate(lines) if '|' in l), 1), 1)
    parts = [[x.strip() for x in l.strip('|').split('|')] for l in lines[at:]]
    return lines[at - 1] if lines else '', [(p[0], p[1]) for p in parts if len(p) > 1 and p[0] and p[1]]


def write(server, w, kind, seed):
    began, way, messages = time.time(), {k: v for k, v in w['way'].items() if k not in ('user', 'store')}, w['messages']
    before, last = messages[:-1], messages[-1]['content']
    assert last.startswith('(') and last.endswith(w['q'])
    out = {'q': w['q'], 'way': kind, 'seed': seed}
    if kind in ('now', 'words'):
        if kind == 'words':
            if OLD not in last:
                return None
            last = last.replace(OLD, WORDS)
        out['text'], out['end'], use = ask(server, way, before + [{'role': 'user', 'content': last}], seed)
        out['tokens'], out['round'] = use['completion_tokens'], use.get('round')
    else:
        if OLD not in last:
            return None
        text, _, use = ask(server, way, before + [{'role': 'user', 'content': f'{last}\n\n({PLAN if kind == "plan" else LONG})'}], seed, 900)
        name, parts = planned(text)
        out['plan'], tokens = text, use['completion_tokens']
        if len(parts) < 3:
            return {**out, 'end': 'no plan', 'text': '', 'tokens': tokens}
        outline = '\n'.join(f'## {a}\n{b}' for a, b in parts)
        out['first'] = round(time.time() - began, 1)
        if kind == 'plan':
            out['text'], out['end'], use = ask(server, way, before + [{'role': 'user', 'content': last.replace(OLD, WHOLE.replace('{0}', f'# {name}\n\n{outline}'))}], seed)
            out['tokens'], out['round'] = tokens + use['completion_tokens'], use.get('round')
        else:
            each = 1500 / len(parts)
            size = f'{max(50, round(.8 * each / 50) * 50)} to {max(50, round(1.2 * each / 50) * 50)}'

            def chapter(i):
                said = FIRST.replace('{0}', name).replace('{1}', outline) + TASK.replace('{0}', parts[i][0]).replace('{1}', size).replace('{2}', OPENS if not i else CLOSES if i == len(parts) - 1 else GOES)
                return ask(server, way, before + [{'role': 'user', 'content': f'{last}\n\n({said})'}], seed + i + 1, round(4 * each + 300))
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                all_ = list(pool.map(chapter, range(len(parts))))
            out['tokens'], out['end'] = tokens + sum(u['completion_tokens'] for _, _, u in all_), ' '.join(e for _, e, _ in all_)
            out['text'] = f'# {name}\n\n' + '\n\n'.join(f'## {p[0]}\n\n{t.strip()}' for p, (t, _, _) in zip(parts, all_))
    out['s'] = round(time.time() - began, 1)
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument('server'), a.add_argument('wishes'), a.add_argument('out')
    a.add_argument('--part', default='0/1'), a.add_argument('--seeds', default='1,2,3'), a.add_argument('--ways', default='now,words,plan,chapters'), a.add_argument('--abreast', type=int, default=3)
    a = a.parse_args()
    i, n = map(int, a.part.split('/'))
    todo = [(w, k, int(s)) for s in a.seeds.split(',') for w in json.load(open(a.wishes, encoding='utf8'))[i::n] for k in a.ways.split(',')]
    with open(a.out, 'a', encoding='utf8') as f, concurrent.futures.ThreadPoolExecutor(a.abreast) as pool:
        for job in concurrent.futures.as_completed([pool.submit(write, a.server, *t) for t in todo]):
            r = job.result()
            if r:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
                f.flush()
                print(r['way'], r['seed'], r['q'], r['tokens'], 'tokens', r['end'], r.get('round') or '', r.get('s'), 's', flush=True)


main()
