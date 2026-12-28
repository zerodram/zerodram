import os, numpy as np, zerodram as zd
np.seterr(all='ignore'); S = os.environ['S']; H = np.load(S + '/t/gap/scout-states.npy'); K = 16; own = np.load(S + '/t/gap/subset.npy').astype('i8')
big = zd.Model(S + '/t/pair/models/qwen4-35b.zdram', 0, 0, int(8.59e9)); scout = big.scout(S + '/t/pair/models/qwen4-35b.scout')
A = np.concatenate([scout.scores(H[i:i + 64]) for i in range(0, len(H), 64)]); B = .2987 * np.concatenate([big.scores(H[i:i + 64])[:, own] for i in range(0, len(H), 64)])
big.sieve(S + '/t/sieve/qwen4-35b.sieve'); I = np.concatenate([scout.select(H[i:i + 1], K, False)[0] for i in range(len(H))]); np.savez(S + '/t/gap/AB.npz', A=A.astype('f2'), B=B.astype('f2'), I=I)
best = A.argmax(1); r = np.arange(len(H)); rank = (B > B[r, best][:, None]).sum(1); gap = B.max(1) - B[r, best]
print('rank of the best word of the network by the table of the model: ', {q: float(np.quantile(rank, q)) for q in (.5, .9, .95, .98, .99, 1)}); print('how much less than the best one', {q: round(float(np.quantile(gap, q)), 2) for q in (.5, .9, .95, .98, .99, 1)})
miss = own[best] != I[:, 0]; p = np.exp(A - A.max(1, keepdims=True)); p = 1 / p.sum(1)
for i in np.where(miss)[0][:24]: print(i, repr(big.decode([int(own[best[i]])])), f'chance {p[i]:.2f} rank {rank[i]} gap {gap[i]:.2f}', '| chosen', repr(big.decode([int(I[i, 0])])))
d = A - B; print('difference of the scores of the 64 best words: mean', np.mean([d[i][np.argsort(-A[i])[:64]].mean() for i in r]), 'spread', np.mean([d[i][np.argsort(-A[i])[:64]].std() for i in r]))
w = np.argsort(-np.abs(d.mean(0)))[:20]; print('words with the largest mean difference', [(big.decode([int(own[x])]), round(float(d[:, x].mean()), 1)) for x in w])
