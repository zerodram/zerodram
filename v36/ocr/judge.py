"""judge.py RESULT.jsonl: words of the scan against the text of the PDF"""
import json, re, sys, difflib, collections
def pages(f): return [json.loads(x) for x in open(f)]
truth, got = pages('truth.jsonl'), pages(sys.argv[1])
words = lambda s: re.findall(r"[\w']+|[^\w\s]", s.replace('\u2019', "'"))
right = n = m = 0; ratio = []
bad = collections.Counter(); added = collections.Counter()
for a, b in zip(truth, got):
    x, y = words(a['text']), words(b['text']); cx, cy = collections.Counter(x), collections.Counter(y)
    right += sum((cx & cy).values()); n += len(x); m += len(y); bad += cx - cy; added += cy - cx
    ratio.append(difflib.SequenceMatcher(None, x, y, autojunk=False).ratio())
print(f'{len(got)} pages, words found {right / n:.4f}, words right {right / m:.4f}, in order {sum(ratio) / len(ratio):.4f}, worst page {min(ratio):.3f}')
if len(sys.argv) > 2: print('missing', bad.most_common(40)); print('added', added.most_common(40))
