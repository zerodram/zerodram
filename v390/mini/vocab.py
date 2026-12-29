"""vocab.py FOLDER: does our vocabulary for MiniCPM5 cut texts into the same tokens as the published tokenizer? FOLDER: the tokenizer of the original.
PYTHONPATH: python, tests and large of the branch mini"""
import itertools, sys, tempfile, random, time, numpy as np
import texts as t  # it takes the tokenizer from sys.argv[1]
import synthetic, zerodram as zd
from zerodram.text import from_minicpm
section, new = from_minicpm(sys.argv[1] + '/tokenizer.json'); print(len(new), 'tokens,', len(section), 'bytes', flush=True)
r = random.Random(7); some = itertools.islice
marks = [' ', '  ', '\n', '\n\n', '\t', '\r\n', '\u00a0', '\u3000', '0', '12', '123', '1234', '12345678', "'s", "'LL", '’s', 'é', 'e\u0301', 'ß', '中文', 'の', 'กำ', '٣٤', '½', '²', '👩‍🔬', '€', '%', '--', '...', '/*', '</div>', 'Hello', 'perché', 'мир', '\u200b', '\ufeff', '\x00', '\x7f', '_', '$x^2$']
def strange():
    for _ in range(1500): yield ''.join(r.choice(marks) for _ in range(r.randrange(1, 30)))
    for _ in range(500): yield ''.join(chr(r.choice([r.randrange(32, 127), r.randrange(160, 0x3000), r.randrange(0x3000, 0xd800), r.randrange(0xe000, 0x20000)])) for _ in range(r.randrange(1, 40)))
def aya():
    for x in t.table('CohereLabs/aya_dataset/data/train-*', ['inputs', 'targets']): yield x['inputs']; yield x['targets']
def programs():
    for x in t.lines('m-a-p/CodeFeedback-Filtered-Instruction/*.jsonl'): yield x['answer']
def sums():
    for x in t.table('open-r1/OpenR1-Math-220k/data/train-*', ['solution']): yield x['solution']
def pages(): yield from (x[:4000] for x in t.turns(*(t.texts(t.WIKI.format(x)) for x in 'it es fr de pt ru zh ja ar ko pl tr vi nl hi uk th he el'.split())))
kinds = dict(strange=strange(), aya=some(aya(), 3000), programs=some(programs(), 700), sums=some(sums(), 500), pages=some(pages(), 760))
with tempfile.TemporaryDirectory() as d:
    synthetic.large(d + '/m.zdram', text=section, layers=1, experts=0, vocab=len(new), dim=64)
    with zd.Model(d + '/m.zdram') as m:
        texts = letters = wrong = back = 0; names = [x for x in t.tok.get_added_vocab()]
        for kind, source in kinds.items():
            n = 0
            for x in source:
                if not x or any(y in x for y in names): continue
                want, got = new[t.encode(x)].tolist(), list(m.encode(x, False)); n += 1; letters += len(x)
                if want != got:
                    wrong += 1
                    if wrong < 6: i = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b), min(len(want), len(got))); print('DIFFERENT', kind, repr(x[:80]), i, want[i:i + 4], got[i:i + 4])
                back += m.decode(got) != x
            texts += n; print(kind, n, 'texts', flush=True)
        named = [int(new[t.tok.convert_tokens_to_ids(x)]) == list(m.encode(x, True))[0] and len(m.encode(x, True)) == 1 for x in names]
        print(f'{texts} texts with {letters} letters, {wrong} different, {back} not the same when they come back; {sum(named)} of {len(named)} names')
