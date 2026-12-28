"""temper.py TAG: errors in the states make the shares of the words flatter or sharper. Is there one factor for all scores that makes up for it? It would cost nothing: it belongs to the last norm.
Two halves of the test texts: the factor that is best in one is judged in the other"""
from light import *
tag = sys.argv[1]; R = Rows(); last = Last(Files()); a = np.load(WORK + '/end.npy', mmap_mode='r'); b = np.load(f'{WORK}/out/{tag}/end.npy', mmap_mode='r'); inside = np.flatnonzero(R.test); say = np.flatnonzero(R.say[inside]); B = [.9, .95, 1., 1.02, 1.04, 1.06, 1.08, 1.1, 1.15, 1.2]
half = torch.from_numpy(np.unique(R.text[inside], return_inverse=True)[1][say] % 2).to(dev); out = []
for i in range(0, len(say), 500):
    x, y = torch.from_numpy(np.array(a[inside[say[i:i + 500]]])).to(dev).float(), torch.from_numpy(np.array(b[say[i:i + 500]])).to(dev).float(); p = last.scores(x).log_softmax(1); s = last.scores(y); out.append(torch.stack([(p.exp() * (p - (s * k).log_softmax(1))).sum(1) for k in B]))
k = torch.cat(out, 1); log('factor, divergence, median, in both halves')
for j, v in enumerate(B): log(f'{v:.2f}  {k[j].mean():.5f}  {k[j].median():.5f}   {k[j][half == 0].mean():.5f} {k[j][half == 1].mean():.5f}')
