"""losses.py MODEL LAST.pt [KIND ...]: how well the original network guesses the test texts, row by row, how far the rounded one is from it there, and what stands where it guesses badly. LAST.pt: the last states that `run --keep` has left."""
import glob
import sys

import numpy as np
import torch
from safetensors import safe_open
from transformers import AutoTokenizer

path, k, kinds = sys.argv[1], torch.load(sys.argv[2], weights_only=False), sys.argv[3:]


def get(name):
    for f in glob.glob(path + '/*.safetensors'):
        with safe_open(f, 'pt') as s:
            if name in s.keys():
                return s.get_tensor(name).float()


tok, order = AutoTokenizer.from_pretrained(path), k['resid']
head = get('lm_head.weight')
head = (get('model.embed_tokens.weight') if head is None else head)[:, order].cuda()
last, test = get('model.norm.weight')[order].cuda(), torch.as_tensor(k['test']).cuda().long()
T = test.shape[1]
scores = lambda x: ((x / (x.square().mean(-1, keepdim=True) + 1e-6).sqrt() * last) @ head.T).log_softmax(-1)
shown = {}
for r, name in enumerate(k['names']):
    s, t = slice(r * T, (r + 1) * T), test[r]
    p, q = scores(k['want'][s].cuda()), scores(k['states'][s].cuda())
    kl, nll = (p.exp() * (p - q)).sum(-1), -p[:-1].gather(1, t[1:, None])[:, 0]
    part = lambda x: ' '.join(f'{v:.2f}' for v in x[:T // 8 * 8 - 8].view(8, -1).mean(1).tolist())
    print(f'{r} {name}: loss {nll.mean():.2f}, median {nll.median():.2f}, by eighths {part(nll[:T - 8]) if T % 8 else part(nll)} | KL {kl.mean():.3f}, median {kl.median():.4f}, by eighths {part(kl)}', flush=True)
    if name in kinds and shown.setdefault(name, 0) < 3:
        shown[name] += 1
        for a in (40, T // 2):  # the tokens with what each of them was worth
            print('   ', ' '.join(f'{tok.decode([x])!r}{"" if v < 4 else f"[{v:.0f}]"}' for x, v in zip(t[a + 1:a + 90].tolist(), nll[a:a + 89].tolist())))
