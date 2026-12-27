import sys, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad/t/small/near-'
def logp(x):
    x = x.astype('d'); x -= x.max(-1, keepdims=True); return x - np.log(np.exp(x).sum(-1, keepdims=True))
a = logp(np.load(S + sys.argv[1] + '.npy').reshape(-1, np.load(S + sys.argv[1] + '.npy').shape[-1]))
for name in sys.argv[2:]:
    b = logp(np.load(S + name + '.npy').reshape(a.shape))
    kl = (np.exp(a) * (a - b)).sum(-1)
    print(f'{name} against {sys.argv[1]}: KL mean {kl.mean():.5f} median {np.median(kl):.5f} most {kl.max():.4f}; same best word {np.mean(a.argmax(-1) == b.argmax(-1)) * 100:.1f} % of {len(kl)}')
