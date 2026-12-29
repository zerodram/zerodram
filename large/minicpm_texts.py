"""Sample texts and test texts for MiniCPM5-15B-A2.5B from public data sets on huggingface.co: minicpm_texts.py MODEL OUT.npz

train, kinds: about 400 rows of 1,024 tokens, and what kind of text each of them is. They are shuffled: any part of them is a sample. A model that is
rounded with texts of one kind spoils the others: a file of gpt-oss that had seen little code could not write programs. So programs, calculations, thoughts,
work with tools, conversations and pages in many languages all have their part.
test, names: 8 rows of every kind. A sample that has 24 tokens in a row in common with a test is left out.

The data sets are read in small pieces, so little of them is downloaded. MODEL: folder with the tokenizer of the original."""
import itertools
import json
import sys

import numpy as np

import texts as other
from compress import log
from texts import LENGTH, MATH, PAGES, WEB, WIKI, encode, fs, grams, table, tok, turns

ROWS, MOST = 400, 1000  # MOST: tokens of a document
BEGIN, OVER, START, STOP = (tok.convert_tokens_to_ids(x) for x in ('<s>', '</s>', '<|im_start|>', '<|im_end|>'))
rng = np.random.default_rng(5)


def talk(messages, **more):
    return encode(tok.apply_chat_template(messages, tokenize=False, **more))


def pair(question, answer):
    return talk([dict(role='user', content=question), dict(role='assistant', content=answer)])


def agents(places):
    """Programs, searches and other work with tools: a part of what the makers of the model have published of its lessons. places [0, 1): where in the
    files. What stands in front of a conversation is the same for many of them, so it is left out."""
    base = 'datasets/openbmb/UltraData-SFT-Agent-2609/data/'
    for i, at in enumerate(places):
        kind = ('Code', 'Tool', 'General', 'Search')[i % 4]
        files = sorted(fs.glob(f'{base}{kind}_*/*.jsonl'))
        path = files[int(at * 7919) % len(files)]
        with fs.open(path, block_size=1 << 20) as f:
            f.seek(int(at * .98 * fs.info(path)['size']))
            f.readline()
            line = f.readline()
        if not line.strip():
            continue
        r = json.loads(line)
        t = talk([{k: v for k, v in m.items() if v and k != 'loss'} | dict(content=m['content'] or '') for m in r['messages']], tools=r['tools'])
        first = [j for j, x in enumerate(t[:-2]) if x == START][1:2]
        if first:
            t = t[first[0]:]
            a = 0 if rng.random() < .2 else rng.integers(max(1, len(t) - MOST))
            yield t[a:a + MOST]


def thoughts(which, skip):
    """Long thoughts about mathematics, science, puzzles and programs."""
    def mathematics():
        for r in table('open-r1/OpenR1-Math-220k/data/train-*', ['problem', 'generations'], which, skip):
            yield pair(r['problem'], r['generations'][0])

    def mixed():
        for r in table('open-thoughts/OpenThoughts-114k/metadata/train-*', ['problem', 'deepseek_reasoning', 'deepseek_solution'], which, skip):
            yield pair(r['problem'], f"<think>\n{r['deepseek_reasoning'].strip()}\n</think>\n\n{r['deepseek_solution'].strip()}")
    return turns(mathematics(), mixed(), mixed())


def world(skip, languages=None):
    """Questions and answers by people."""
    for r in table('CohereLabs/aya_dataset/data/train-*', ['inputs', 'targets', 'language'], skip=skip):
        if languages is None or r['language'] in languages:
            yield pair(r['inputs'], r['targets'])


def code(skip):
    for i, r in enumerate(other.lines('m-a-p/CodeFeedback-Filtered-Instruction/*.jsonl')):
        if i >= skip:
            yield pair(r['query'], r['answer'])


def chats(pattern, which, skip=0):
    for r in table(pattern, ['messages'], which, skip):
        if all(m['content'] for m in r['messages']):
            yield talk([dict(role=m['role'], content=m['content']) for m in r['messages'][:12]])


def pages(docs):
    """Texts without a conversation."""
    for t in docs:
        if t and len(t) > 800:
            a = rng.integers(len(t) - 12000 + 1) if len(t) > 12000 else 0
            yield [BEGIN] * int(a == 0) + encode(t[a:a + 12000]) + [OVER]


def languages(which, skip):
    """Chinese and English, the languages of its makers, Italian, those that most people speak, and others."""
    names = 'zh it es fr de zh pt ru ja it ar ko zh en pl tr it vi nl hi uk'.split()
    more = 'cmn_Hani ita_Latn spa_Latn fra_Latn deu_Latn cmn_Hani ita_Latn por_Latn rus_Cyrl jpn_Jpan arb_Arab kor_Hang'.split()
    get = lambda pattern, names: [other.texts(pattern.format(x), which=which, skip=skip + 1500 * names[:i].count(x)) for i, x in enumerate(names)]
    return pages(turns(*itertools.chain(*zip(get(WIKI, names), get(PAGES, more) * 2))))


def pack(docs, count, most=MOST):
    """Rows of tokens. Of a long document they get one part, often the first or the last one."""
    buf = []
    while len(buf) < count * LENGTH:
        t = next(docs)
        if len(t) > most:
            a = rng.choice([0, len(t) - most, rng.integers(len(t) - most + 1)], p=[.35, .15, .5])
            t = t[a:a + most]
        buf += t
    return np.array(buf[:count * LENGTH], 'i4').reshape(count, LENGTH)


def pieces(x):
    """A number for every 24 tokens in a row, 0 where a message begins or ends."""
    names = np.pad((x == START) | (x == STOP) | (x == BEGIN) | (x == OVER), ((0, 0), (1, 0))).cumsum(1)
    return np.where(names[:, 24:] > names[:, :-24], np.uint64(0), grams(x))


def main():
    italian = ['Italian']
    chat = 'HuggingFaceH4/ultrachat_200k/data/train_sft-*'
    tests = dict(agent=(agents(rng.permutation(np.linspace(.013, .987, 24))), MOST), code=(code(0), MOST), math=(chats(MATH, 0), MOST),
                 thoughts=(thoughts(0, 0), MOST), talk=(chats(chat, 0), MOST), italian=(world(0, italian), MOST), world=(world(0), MOST),
                 pages=(languages(0, 0), 300))
    samples = dict(agent=(agents(rng.permutation(np.linspace(.004, .996, 240))), .15), code=(code(5000), .16), math=(chats(MATH, 1), .08),
                   thoughts=(thoughts(-1, 0), .18), talk=(turns(chats(chat, 1), chats('HuggingFaceTB/smoltalk/data/all/train-*', 4)), .10),
                   italian=(world(60000, italian), .04), world=(world(20000), .10), web=(pages(other.texts(WEB, which=2)), .04), pages=(languages(-1, 1000), .15))
    assert abs(sum(share for _, share in samples.values()) - 1) < 1e-9
    test, train = [(name, pack(docs, 8, most)) for name, (docs, most) in tests.items()], []
    for name, rows in test:
        log('test', name, rows.shape, repr(tok.decode(rows[0, :30])))
    for name, (docs, share) in samples.items():
        train.append(pack(docs, round(ROWS * share)))
        log('samples', name, train[-1].shape, repr(tok.decode(train[-1][1, :30])))
    names, test = np.array([name for name, rows in test for _ in rows]), np.concatenate([rows for _, rows in test])
    same, left, kinds = np.setdiff1d(pieces(test), [np.uint64(0)]), [], []
    for name, rows in zip(samples, train):
        found = np.isin(pieces(rows), same)
        left.append(rows[~found.any(1)])
        kinds += [name] * len(left[-1])
        example = tok.decode(rows[np.unravel_index(found.argmax(), found.shape)[0]][found.argmax() % found.shape[1]:][:24])
        log(f'{name}: {len(rows) - len(left[-1])} of {len(rows)} samples have something in common with a test', repr(example) * bool(found.any()))
    order = rng.permutation(len(kinds))
    train = np.concatenate(left)[order]
    train[:, 0] = test[:, 0] = BEGIN  # as in all conversations, a part from the middle of a text, too
    np.savez(sys.argv[2], train=train, kinds=np.array(kinds)[order], test=test, names=names)
    log(len(order), 'samples are left')


if __name__ == '__main__':
    main()
