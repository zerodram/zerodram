"""Sample texts and test texts for Qwen3.8-27B from public data sets on huggingface.co: qwen38_texts.py MODEL OUT.npz

train: 336 rows of 2,048 tokens. Two thirds of them hold what the model itself has written with its original weights: thoughts about long texts,
answers without thoughts, programs and documents that it continued (shisuiki/Qwen3.8-27B-Traces), and its work with a terminal
(ukisai/Qwen3.8-27B-multi-turn-agent-sft). The others are questions and answers in many languages, Italian above all, programs and pages. They are
shuffled: any part of them is a sample.
test, names: 8 rows of every kind, and the passages of a public comparison of GGUF files as llama.cpp reads them. A sample that has 24 tokens in a
row in common with a test is left out.
own, own_test: which tokens the model itself writes. Only the answers after these count in the statistics, see `weights` in compress.py.

Each kind gets a share of the rows, not of what happens to be long: the texts of the first compressions had no thoughts at all, and in the statistics a
kind counts as much as it has rows. The data sets are read in small pieces, so little of them is downloaded. MODEL: a folder with the tokenizer, or its
place on huggingface.co."""
import itertools
import sys

import numpy as np

import texts as other
from compress import OWN, log, signed
from texts import PAGES, WEB, WIKI, encode, fs, grams, table, tok

LENGTH, ROWS, MOST = 2048, 336, 2000  # MOST: tokens of a document
CONTEXT = 384  # tokens of the question before the beginning of a long answer
FULL = 512  # tokens of a passage of the public comparison
START, STOP, END = (tok.convert_tokens_to_ids(x) for x in ('<|im_start|>', '<|im_end|>', '<|endoftext|>'))
NAME, = encode('assistant')
TRACES, AGENTS = 'shisuiki/Qwen3.8-27B-Traces/data/train-*', 'ukisai/Qwen3.8-27B-multi-turn-agent-sft/*.parquet'
rng = np.random.default_rng(5)


def own(tokens):
    """With a sign on what the model writes: all after <|im_start|>assistant and the new line, up to <|im_end|>."""
    return signed(tokens, START, STOP, lambda t, i: i + 3 if t[i + 1:i + 2] == [NAME] else None)


def template(messages, **more):
    return own(encode(tok.apply_chat_template(messages, tokenize=False, **more)))


def pair(question, answer):
    return template([dict(role='user', content=question), dict(role='assistant', content=answer)], enable_thinking=False)


def traces(sources, which, step=1):
    """What the model wrote, with a part of what it had read before. Of a long answer the beginning, and in one of two the end as well: thoughts can
    be long, and how they end matters."""
    for i, r in enumerate(table(TRACES, ['source', 'prompt_token_ids', 'response_token_ids'], which)):
        if r['source'] not in sources or i % step:
            continue
        p, a = r['prompt_token_ids'], r['response_token_ids']
        t, mine = list(p) + list(a), [False] * len(p) + [True] * len(a)
        begin = max(0, len(p) - CONTEXT) if len(a) > MOST - CONTEXT else max(0, len(t) - MOST)
        yield [x | OWN * m for x, m in zip(t[begin:begin + MOST], mine[begin:begin + MOST])]
        if len(a) > 2 * MOST and rng.random() < .5:
            yield [x | OWN for x in a[-MOST:]]


def agents(skip, step):
    """The model works with a terminal: its thoughts, commands, and what the terminal answers."""
    for i, r in enumerate(table(AGENTS, ['conversations'], skip=skip)):
        if i % step == 0 and r['conversations'] and all(m['content'] for m in r['conversations']):
            yield template([dict(role=m['role'], content=m['content']) for m in r['conversations'][:16]])


def world(skip, languages=None, other_than=()):
    """Questions and answers by people."""
    for r in table('CohereLabs/aya_dataset/data/train-*', ['inputs', 'targets', 'language'], skip=skip):
        if (languages is None or r['language'] in languages) and r['language'] not in other_than:
            yield pair(r['inputs'], r['targets'])


def code(skip):
    for i, r in enumerate(other.lines('m-a-p/CodeFeedback-Filtered-Instruction/*.jsonl')):
        if i >= skip:
            yield pair(r['query'], r['answer'])


def pages(docs):
    """Texts without a conversation: the model continues them."""
    for t in docs:
        if t and len(t) > 800:
            a = rng.integers(len(t) - 12000 + 1) if len(t) > 12000 else 0
            yield [x | OWN for x in encode(t[a:a + 12000]) + [END]]


def languages(which, skip):
    """Italian, the second language of the app, those that most people speak, and others."""
    names = 'it it es fr de it pt ru zh ja ar ko it en pl tr vi nl hi uk'.split()
    more = 'ita_Latn spa_Latn fra_Latn deu_Latn ita_Latn por_Latn rus_Cyrl cmn_Hani jpn_Jpan arb_Arab kor_Hang'.split()
    get = lambda pattern, names: [other.texts(pattern.format(x), which=which, skip=skip + 1500 * names[:i].count(x)) for i, x in enumerate(names)]
    return pages(other.turns(*itertools.chain(*zip(get(WIKI, names), get(PAGES, more) * 2))))


def pack(docs, count, most=MOST):
    """Rows of tokens, and which of them the model writes. Of a long document they get one part, often the first one."""
    buf = []
    while len(buf) < count * LENGTH:
        t = next(docs)
        if len(t) > most:
            a = 0 if rng.random() < .4 else rng.integers(len(t) - most + 1)
            t = t[a:a + most]
        buf += [END, t[0] & ~OWN, *t[1:]]  # nobody can know what comes after another text
    rows = np.array(buf[:count * LENGTH], 'i8').reshape(count, LENGTH)
    return (rows & (OWN - 1)).astype('i4'), rows >= OWN


def passages():
    """The texts of the public comparison as llama.cpp reads them: pieces of 512 tokens, names of tokens are ordinary text. What follows them in a row
    does not count."""
    import urllib.request
    wiki = ''.join(r['text'] for r in table('Salesforce/wikitext/wikitext-2-raw-v1/test-*', ['text']))[200000:240000]
    base = 'https://raw.githubusercontent.com/ggml-org/llama.cpp/f5e6915c28f10330885fcb9243a93ae98d3115ab/'
    read = lambda x: urllib.request.urlopen(base + x, timeout=60).read().decode()
    program = read('common/chat.cpp')[20000:34000] + '\n\n' + read('gguf-py/gguf/gguf_reader.py')[:14000]
    for name, text, count in ('wiki', wiki, 6), ('code', program, 4):
        t = np.array(tok(text, add_special_tokens=False, split_special_tokens=True)['input_ids'], 'i4')
        rows, rest = t[:count * FULL].reshape(count, FULL), t[count * FULL:]
        rows = np.concatenate([rows, np.resize(rest, (count, LENGTH - FULL))], 1)
        yield f'public {name}', (rows, np.ones(rows.shape, bool))


def pieces(x):
    """A number for every 24 tokens in a row, 0 where a message begins or ends."""
    marks = np.pad(np.isin(x, [START, STOP, END]), ((0, 0), (1, 0))).cumsum(1)
    return np.where(marks[:, 24:] > marks[:, :-24], np.uint64(0), grams(x))


def fronts():
    """What many conversations have in common: the beginning of a message of the system, of a terminal."""
    some = [(np.array(x, 'i8') & (OWN - 1)).astype('i4')[None] for x in itertools.islice(agents(0, 400), 6)]  # one row each
    tasks, often = np.unique(np.concatenate([np.unique(pieces(x)) for x in some]), return_counts=True)
    return np.concatenate([[np.uint64(0)], tasks[often > 1]])


def main():
    italian, others = ['Italian'], ['Italian', 'English']
    # the traces are in six files: the tests come from the last one, the samples from the others
    tests = dict(think=(traces({'longalign_think'}, 5), MOST), answer=(traces({'longalign_nothink', 'nothink_math', 'nothink_stem'}, 5), MOST),
                 continued=(traces({'raw_code', 'raw_doc', 'raw_synth'}, 5), MOST), agent=(agents(14000, 25), MOST),
                 italian=(world(0, italian), MOST), world=(world(0, other_than=others), MOST), code=(code(0), MOST),
                 web=(pages(other.texts(WEB)), MOST), pages=(languages(0, 0), 300))
    think = lambda: other.turns(*(traces({'longalign_think'}, k) for k in range(5)))
    answer = lambda: other.turns(*(traces({'longalign_nothink', 'nothink_math', 'nothink_stem'}, k) for k in range(5)))
    continued = lambda: other.turns(*(traces({'raw_code', 'raw_doc', 'raw_synth'}, k, 3) for k in range(5)))
    samples = dict(think=(think(), .27), answer=(answer(), .13), continued=(continued(), .08), agent=(agents(0, 7), .13),
                   italian=(world(60000, italian), .07), world=(world(20000, other_than=others), .05), code=(code(5000), .08),
                   web=(pages(other.texts(WEB, which=2)), .05), pages=(languages(-1, 1000), .14))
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
    same, left, owns, kinds = np.setdiff1d(pieces(test), fronts()), [], [], []
    for name, (rows, says) in zip(samples, train):
        found = np.isin(pieces(rows), same)
        left.append(rows[~found.any(1)])
        owns.append(says[~found.any(1)])
        kinds += [name] * len(left[-1])
        example = tok.decode(rows[np.unravel_index(found.argmax(), found.shape)[0]][found.argmax() % found.shape[1]:][:24])
        log(f'{name}: {len(rows) - len(left[-1])} of {len(rows)} samples have something in common with a test', repr(example) * bool(found.any()))
    order = rng.permutation(sum(len(x) for x in left))
    train, says, kinds = np.concatenate(left)[order], np.concatenate(owns)[order], np.array(kinds)[order]
    train[:, 0] = test[:, 0] = END
    says[:, 0] = own_test[:, 0] = False
    np.savez(sys.argv[2], train=train, own=says, kinds=kinds, test=test, names=names, own_test=own_test)
    log(len(train), 'samples are left,', f'{says.mean():.2f} of their tokens written by the model,', ' '.join(
        f'{k} {(kinds == k).sum()}' for k in samples))


if __name__ == '__main__':
    main()
