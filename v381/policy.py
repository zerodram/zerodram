"""How many guesses per pass are worth their time, if the predictor says how sure it is"""
import numpy as np, sys
from accept import choose
z = np.load('dflare.npz'); P, R, B = [], [], []
for k in range(12):
    top, score, want, at = (z[f'{a}{k}'] for a in ('top', 'score', 'want', 'at'))
    for i, t in enumerate(at):
        for j in range(7):
            w = np.exp((score[i, j].astype('f8') - score[i, j, 0]) / .6); w /= w.sum(); g = choose(top[i, j], score[i, j], k, t + 1 + j); P.append(w[list(top[i, j]).index(g)]); R.append(g == want[i, j]); B.append(w[0])
P, R = np.array(P).reshape(-1, 7), np.array(R).reshape(-1, 7); run = np.cumprod(R, 1)
print('how often it is right when it is so sure (place 1; place 2 after a right one; place 3 after two)')
for a, b in ((0, .3), (.3, .5), (.5, .7), (.7, .85), (.85, .95), (.95, .99), (.99, 1.01)):
    line = []
    for j in range(3): m = (P[:, j] >= a) & (P[:, j] < b) & (run[:, j - 1] > 0 if j else True); line.append(f'{R[m, j].mean():.2f} of {m.sum():3d}' if m.sum() else '-')
    print(f'{a:.2f}-{b:.2f}:', '   '.join(line))
# chance from the sureness: a fit per place, log odds of p -> log odds of right, on odd conversations, used on all
def fit(x, y):
    X = np.stack([np.ones_like(x), x], 1); w = np.zeros(2)
    for _ in range(30): q = 1 / (1 + np.exp(-X @ w)); w += np.linalg.solve((X.T * (q * (1 - q) + 1e-6)) @ X + 1e-2 * np.eye(2), X.T @ (y - q) - 1e-2 * w)
    return w
odds = np.log(np.clip(P, 1e-3, .9995) / (1 - np.clip(P, 1e-3, .9995))); C = np.empty_like(P)
for j in range(7): m = run[:, j - 1] > 0 if j else np.ones(len(P), bool); w = fit(odds[m, j], R[m, j].astype(float)); C[:, j] = 1 / (1 + np.exp(-(w[0] + w[1] * odds[:, j]))); print('place', j + 1, 'fit', w.round(2)) if j < 4 else None
C = np.cumprod(C, 1)
for name, base, row, guess, choice in (('now, 8.6 GB', 27.5, 8.1, 0, 3.9), ('all in memory', 11.2, 8.1, 0, 3.9), ('+ quick choice', 11.2, 8.1, 0, .8), ('best tenth, quick choice', 12.3, 6.3, 0, .8)):
    print(f'{name}: without guesses {1000 / (base + row + choice):.1f} words/s;', end=' ')
    for draft in (6., 4.):
        for most in (3, 4):
            rate = .05
            for _ in range(30):
                gain = np.cumsum(C[:, :most] - rate * row, 1); r = np.where(gain.max(1) > 0, gain.argmax(1) + 1, 0); words = 1 + np.array([run[i, :r[i]].sum() for i in range(len(r))]); time = base + row * (1 + r) + draft + choice * words; rate = words.sum() / time.sum()
            used = np.array([C[i, :r[i]].size for i in range(len(r))]); right = np.array([run[i, :r[i]].sum() for i in range(len(r))]); print(f'guess {draft:.0f} ms, up to {most}: {1000 * rate:.1f} ({1 + r.mean():.2f} rows, {words.mean():.2f} words, {right.sum() / used.sum():.0%} right)', end='; ')
    print()
