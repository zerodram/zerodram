"""Sample texts and test texts for Muse Glimmer 1.5 from public data sets on huggingface.co: glimmer_texts.py MODEL OUT.npz

train: about 400 rows of 1,024 tokens. More than half are conversations of the model itself (DaoCloud/Muse-Glimmer-OPB-100K), also while it uses a computer
(Satgoy152/Muse-Glimmer-SWE-Gym-2k), the others are questions, programs and pages in many languages. They are shuffled: any part of them is a sample.
test, names: 8 rows from each of 7 kinds of sources, and the 14 passages of a public comparison of GGUF files, dev72372672/
Muse-Glimmer-1.5-30B-GGUF-quant-comparison-KLD-benchmark-12GB, one at the beginning of each row. A sample that has 24 tokens in a row in common with a test is
left out.
own, own_test: which of the tokens the model itself writes: the messages of the assistant, and pages without a conversation. See `weights` in compress.py.

The data sets are read in small pieces, so little of them is downloaded. MODEL: the original, a folder or its place on huggingface.co."""
import itertools
import json
import sys
import urllib.request

import numpy as np

import texts as other
from compress import OWN, log, signed
from texts import LENGTH, PAGES, WEB, WIKI, encode, fs, grams, table, tok, turns
from zerodram.text import glimmer

ROWS, MOST = 400, 1000  # MOST: tokens of a document
FULL = 512  # tokens of a passage of the public comparison
BEGIN, OVER, START, STOP = (tok.convert_tokens_to_ids(f'<|{x}|>') for x in ('begin_of_text', 'end_of_text', 'start', 'eot'))
NAME, = encode('assistant')
SYSTEM = {k: encode(glimmer(n)[0]) for k, n in dict(low=8, medium=32, high=256, xhigh=512).items()}
rng = np.random.default_rng(3)


def template(strength, messages, **more):
    return encode(tok.apply_chat_template(messages, tokenize=False, reasoning_effort=strength, **more))


def own(tokens):
    """With a sign on what the model writes: all behind its name, up to the end of its turn. That may be several messages, each with the name of who shall
    read it."""
    return signed(tokens, START, STOP, lambda t, i: i + 2 if t[i + 1:i + 2] == [NAME] else None)


def headed(strength, tokens):
    """A conversation with the first message that the engine writes: that of version 1.5 without the date."""
    return SYSTEM[strength] + own(tokens[tokens.index(STOP) + 1:])


def pair(question, answer):
    return headed('low', template('low', [dict(role='user', content=question), dict(role='assistant', content=answer)]))


def talks(places, each):
    """Conversations that version 1.0 has written, whose tokens are the same, from some places [0, 1) of the file. It begins with short thoughts
    and ends with long ones."""
    path = 'datasets/DaoCloud/Muse-Glimmer-OPB-100K/muse_opb_onpolicy_100k.jsonl'
    size = fs.info(path)['size']
    with fs.open(path, block_size=1 << 20) as f:
        for at in places:
            f.seek(int(at * size))
            f.readline()
            rows = [json.loads(x) for x in itertools.islice(f, 8)]
            for r in list({r['primary_id']: r for r in rows}.values())[:each]:  # the last row of a conversation has all of it
                yield headed(r['reasoning_strength'], r['input_ids'])


def agents(skip, step):
    """The model repairs programs with a shell."""
    for i, r in enumerate(table('Satgoy152/Muse-Glimmer-SWE-Gym-2k/train/train-*', skip=skip)):
        if i % step:
            continue
        chat = [{k: v for k, v in m.items() if v} for m in r['messages']]
        for c in (c for m in chat for c in m.get('tool_calls', ())):
            a = c['function']['arguments']
            c['function'] = dict(c['function'], arguments=json.loads(a) if isinstance(a, str) else a)
        yield own(template(r['reasoning_strength'], chat, tools=json.loads(r['tools'])))


def world(skip, languages=None):
    """Questions and answers by people."""
    for r in table('CohereLabs/aya_dataset/data/train-*', ['inputs', 'targets', 'language'], skip=skip):
        if languages is None or r['language'] in languages:
            yield pair(r['inputs'], r['targets'])


def code(skip):
    for i, r in enumerate(other.lines('m-a-p/CodeFeedback-Filtered-Instruction/*.jsonl')):
        if i >= skip:
            yield pair(r['query'], r['answer'])


def pages(docs):
    """Texts without a conversation."""
    for t in docs:
        if t and len(t) > 800:
            a = rng.integers(len(t) - 12000 + 1) if len(t) > 12000 else 0
            yield [BEGIN] * int(a == 0) + [x | OWN for x in encode(t[a:a + 12000]) + [OVER]]


def languages(which, skip):
    """Italian, the second language of the app, those that most people speak, and others."""
    names = 'it it es fr de it pt ru zh ja ar ko it en pl tr vi nl hi uk'.split()
    more = 'ita_Latn spa_Latn fra_Latn deu_Latn ita_Latn por_Latn rus_Cyrl cmn_Hani jpn_Jpan arb_Arab kor_Hang'.split()
    get = lambda pattern, names: [other.texts(pattern.format(x), which=which, skip=skip + 1500 * names[:i].count(x)) for i, x in enumerate(names)]
    return pages(turns(*itertools.chain(*zip(get(WIKI, names), get(PAGES, more) * 2))))


def pack(docs, count, most=MOST):
    """Rows of tokens, and which of them the model writes. Of a long document they get one part, often the first one."""
    buf = []
    while len(buf) < count * LENGTH:
        t = next(docs)
        if len(t) > most:
            a = 0 if rng.random() < .4 else rng.integers(len(t) - most + 1)
            t = t[a:a + most]
        buf += [t[0] & ~OWN, *t[1:]]  # nobody can know what comes after another text
    rows = np.array(buf[:count * LENGTH], 'i4').reshape(count, LENGTH)
    return rows & (OWN - 1), rows >= OWN


def passages():
    """The texts of the public comparison as llama.cpp reads them: pieces of 512 tokens that begin with <|begin_of_text|>, names of tokens are ordinary
    text. What follows them in a row does not count."""
    wiki = ''.join(r['text'] for r in table('Salesforce/wikitext/wikitext-2-raw-v1/test-*', ['text']))[200000:240000]
    base = 'https://raw.githubusercontent.com/ggml-org/llama.cpp/f5e6915c28f10330885fcb9243a93ae98d3115ab/'
    read = lambda x: urllib.request.urlopen(base + x, timeout=60).read().decode()
    program = read('common/chat.cpp')[20000:34000] + '\n\n' + read('gguf-py/gguf/gguf_reader.py')[:14000]
    messages, after = list(table('OpenAssistant/oasst2/data/validation-*')), {}
    for m in messages:
        after.setdefault(m['parent_id'], []).append(m)
    threads = []
    for m in sorted((m for m in messages if m['parent_id'] is None and m['lang'] == 'en'), key=lambda m: m['message_id']):
        t = [m]
        while t[-1]['message_id'] in after:
            t.append(min(after[t[-1]['message_id']], key=lambda m: (9 if m['rank'] is None else m['rank'], m['message_id'])))
        if len(t) > 1:
            threads.append('\n\n'.join(('User: ' if m['role'] == 'prompter' else 'Assistant: ') + m['text'].strip() for m in t))
    for name, text, count in ('wiki', wiki, 6), ('code', program, 4), ('chat', '\n\n---\n\n'.join(threads)[:40000], 4):
        t = np.array([BEGIN] + tok(text, add_special_tokens=False, split_special_tokens=True)['input_ids'], 'i4')
        rows, rest = t[:count * FULL].reshape(count, FULL), t[count * FULL:]
        rows[:, 0] = BEGIN
        rows = np.concatenate([rows, np.resize(rest, (count, LENGTH - FULL))], 1)
        yield f'public {name}', (rows, np.ones(rows.shape, bool))


def pieces(x):
    """A number for every 24 tokens in a row, 0 where a message begins or ends."""
    names = np.pad(x >= BEGIN, ((0, 0), (1, 0))).cumsum(1)
    return np.where(names[:, 24:] > names[:, :-24], np.uint64(0), grams(x))


def fronts():
    """What stands in front of all conversations, and what the tasks for the shell have in common."""
    tools = json.loads(next(table('Satgoy152/Muse-Glimmer-SWE-Gym-2k/train/train-*', ['tools']))['tools'])
    known = [pieces(np.array([x])) for n, s in SYSTEM.items() for x in (s, template(n, [dict(role='user', content='?')], tools=tools))]
    tasks, often = np.unique(np.concatenate([np.unique(pieces(np.array([x]) & (OWN - 1))) for x in itertools.islice(agents(0, 400), 4)]), return_counts=True)
    return np.concatenate([[np.uint64(0)], *(x.ravel() for x in known), tasks[often > 1]])


def main():
    italian = ['Italian']
    tests = dict(own=(talks(rng.permutation(np.linspace(.01, .99, 24)), 1), MOST), agent=(agents(1500, 25), MOST), world=(world(0), MOST),
                 italian=(world(0, italian), MOST), code=(code(0), MOST), web=(pages(other.texts(WEB)), MOST), pages=(languages(0, 0), 300))
    samples = dict(own=(talks(rng.permutation(np.linspace(.003, .997, 200)), 2), .50), agent=(agents(0, 9), .15), world=(world(20000), .05),
                   italian=(world(60000, italian), .02), code=(code(5000), .08), web=(pages(other.texts(WEB, which=2)), .05), pages=(languages(-1, 1000), .15))
    assert abs(sum(share for _, share in samples.values()) - 1) < 1e-9
    test, train = [(name, pack(docs, 8, most)) for name, (docs, most) in tests.items()] + list(passages()), []
    for name, (rows, says) in test:
        r, t = next(iter(np.argwhere(says[:, 5:] & ~says[:, 4:-1])), (0, 0))  # where it begins to write
        log('test', name, rows.shape, f'{says.mean():.2f} its own', repr(tok.decode(rows[r, t:t + 5])), '|', repr(tok.decode(rows[r, t + 5:t + 25])))
    for name, (docs, share) in samples.items():
        rows, says = pack(docs, round(ROWS * share))
        train.append((rows, says))
        log('samples', name, rows.shape, f'{says.mean():.2f} its own', repr(tok.decode(rows[1, :30])))
    names, own_test = np.array([name for name, (rows, _) in test for _ in rows]), np.concatenate([says for _, (_, says) in test])
    test = np.concatenate([rows for _, (rows, _) in test])
    same, left, owns = np.setdiff1d(pieces(test), fronts()), [], []
    for name, (rows, says) in zip(samples, train):
        found = np.isin(pieces(rows), same)
        left.append(rows[~found.any(1)])
        owns.append(says[~found.any(1)])
        example = tok.decode(rows[np.unravel_index(found.argmax(), found.shape)[0]][found.argmax() % found.shape[1]:][:24])
        log(f'{name}: {len(rows) - len(left[-1])} of {len(rows)} samples have something in common with a test', repr(example) * bool(found.any()))
    order = rng.permutation(sum(len(x) for x in left))
    train, says = np.concatenate(left)[order], np.concatenate(owns)[order]
    train[:, 0] = test[:, 0] = BEGIN  # a part from the middle of a text, too: without it some layers cannot see where the text begins
    np.savez(sys.argv[2], train=train, own=says, test=test, names=names, own_test=own_test)
    log(len(train), 'samples are left')


if __name__ == '__main__':
    main()
