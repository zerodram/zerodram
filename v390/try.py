"""try.py FILE.zdram [TEXTS] [TAG]: the engine reads some of the test texts with a file. How far its shares of all words are from those of the original, and from what run.py has
seen with the same numbers (WORK/out/TAG/end.npy). ENGINE: folder of the source, ZERODRAM_LIBRARY: its library"""
import os, sys; sys.path.insert(0, os.environ.get('ENGINE', '/content/z') + '/python')
from light import *
import zerodram as zd
path, many = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 6; R = Rows(); last = Last(Files()); end = np.load(WORK + '/end.npy', mmap_mode='r'); tests = np.unique(R.text[R.test]); mine = np.load(f'{WORK}/out/{sys.argv[3]}/end.npy', mmap_mode='r') if len(sys.argv) > 3 else None
at = np.cumsum([0] + [R.first[t + 1] - R.first[t] for t in tests]); m = zd.Model(path, 0, 0, int(float(os.environ.get('GB', 6)) * 1e9)); log(path, m.vocab, 'words in the table'); total = []
def far(p, q): return torch.stack([(p.exp() * (p - q)).sum(1), (p.argmax(1) == q.argmax(1)).float()])
for i, t in enumerate(tests[:many]):
    a, b = R.first[t], R.first[t + 1]; ids, say = R.ids[a:b], np.flatnonzero(R.say[a:b]); t1 = time.time()
    with m.session(len(ids)) as s: h = np.concatenate([zd.run([(s, ids[j:j + 128].tolist())])[0] for j in range(0, len(ids), 128)])
    t1 = time.time() - t1; got = []
    for j in range(0, len(say), 64):
        k = say[j:j + 64]; q = torch.from_numpy(m.scores(h[k])).to(dev).log_softmax(1); gpu_ = lambda x, k: last.scores(torch.from_numpy(np.array(x[k])).to(dev).float()).log_softmax(1); got.append(torch.cat([far(gpu_(end, a + k), q)] + ([far(gpu_(mine, at[i] + k), q)] if mine is not None else [])))
    got = torch.cat(got, 1); total.append(got); log(f'text {t}: {len(ids)} words in {t1:.0f} s, from the original {got[0].mean():.4f}, same first word {got[1].mean():.3f}' + (f'; from the numbers on the card {got[2].mean():.5f}, {got[3].mean():.3f}' if mine is not None else ''))
got = torch.cat(total, 1); log('together', ' '.join(f'{x:.5f}' for x in got.mean(1).tolist()))
