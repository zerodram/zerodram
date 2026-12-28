"""exam.py TAG [QUESTIONS]: questions of MMLU (cais/mmlu, MIT licence), answered at once with one letter, by the original and by the lighter model with the corrections of mend.py"""
from dense import *
from huggingface_hub import snapshot_download
from tokenizers import Tokenizer
import pyarrow.parquet as pq
tag, many = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 800; f = Files(); seen = dict(np.load(HERE + '/inputs.npz')); path = f'{WORK}/out/{tag}'; mend = np.load(path + '/mend.npz'); tok = Tokenizer.from_file(MODEL + '/tokenizer.json')
rows = pq.read_table(glob.glob(snapshot_download('cais/mmlu', repo_type='dataset', allow_patterns='all/test-*') + '/all/test-*')[0]).to_pylist(); rng = np.random.default_rng(5); rows = [rows[i] for i in rng.permutation(len(rows))]
TOP_TEXT = '<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\n\nReasoning: low\n\n# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|><|start|>user<|message|>'
def ask(q): return TOP_TEXT + 'Answer the question with the letter of the right answer only.\n\n' + q['question'].strip() + '\n' + ''.join(f'\n{x}. {c}' for x, c in zip('ABCD', q['choices'])) + '<|end|><|start|>assistant<|channel|>final<|message|>'
ids, right = [], []
for q in rows:
    t = tok.encode(ask(q), add_special_tokens=False).ids
    if len(t) <= 400: ids.append(t); right.append(q['answer'])
    if len(ids) == many: break
letters = [tok.encode(x, add_special_tokens=False).ids[0] for x in 'ABCD']; right = torch.tensor(right, device=dev); T = Texts([len(t) for t in ids]); flat = torch.tensor([v for t in ids for v in t]); ends = torch.from_numpy(T.first[1:] - 1).to(dev); log(len(ids), 'questions,', len(flat), 'tokens', letters, repr(tok.decode(ids[0], skip_special_tokens=False)[-200:]))
x = f.raw('model.embed_tokens.weight')[flat].half().to(dev); X = {'original': x, 'lighter': x.clone(), 'lighter, corrected': x.clone()}
def full(q, k, c): k = k.to(dev); t = torch.where(k & 15 > 0, 2 + (k >> 4), torch.zeros_like(k)).float().repeat_interleave(4, 0).repeat_interleave(32, 1); return (t * (2 * q.to(dev).float() + 1) * c.to(dev)).half()
def step(a, x):
    """One layer with states in half precision, part by part"""
    y = x.float(); y += T.attend(a, y); c = unit(y) * a.n2; best, share, _ = choose(a, c); y += mix(a, c, best, share, F16); return y.half()
for l in range(L):
    a = Layer(f, l); X['original'] = step(a, X['original']); d = torch.load(f'{path}/{l}.pt', map_location='cpu', weights_only=True); light = {e: (full(y['qa'], y['ka'], y['ca']), y['ab'].to(dev), full(y['qb'], y['kb'], y['cb']), y['bb'].to(dev)) for e, y in d.items()}; W0, b0 = dict(a.W), dict(a.b)
    for i, z in enumerate(torch.load(f'{path}/{l}-looks.pt', map_location='cpu', weights_only=True)):
        V = z['q'].to(dev).float() * z['c'].to(dev) / 4; back = torch.empty_like(V); back[:, slice(None) if i else PLACE] = V; zero, by = torch.from_numpy(seen['ao'[i] + str(l)]).to(dev).float(); back /= by[:, None]
        for k, w in [('o', back)] if i else zip('qkv', back.split(SPLIT, 1)): a.b[k] = b0[k] + zero @ (W0[k] - w); a.W[k] = w.contiguous()
    a.light = light; X['lighter'] = step(a, X['lighter'])
    a.light = {e: (A, ab, (B.float() * (q := float(mend[f'v{l}-{e}']))).half(), q * (bb - torch.from_numpy(mend[f'z{l}-{e}']).to(dev)) + torch.from_numpy(mend[f'm{l}-{e}']).to(dev)) for e, (A, ab, B, bb) in light.items()}; X['lighter, corrected'] = step(a, X['lighter, corrected']); log(l, f'{torch.cuda.max_memory_allocated() / 1e9:.1f} GB'); del a, light, d, V, back, W0, b0; torch.cuda.empty_cache()
last = Last(f); s = {k: last.scores(x[ends].float()) for k, x in X.items()}; first = s['original'].log_softmax(1); said = {k: v[:, letters].argmax(1) for k, v in s.items()}
for k, v in s.items():
    v = v.log_softmax(1); ok = said[k] == right; was = said['original'] == right
    log(f'{k}: {ok.float().mean():.4f} right; share of the four letters {v[:, letters].exp().sum(1).mean():.3f}; same letter as the original {(said[k] == said["original"]).float().mean():.4f}; right only here {int((ok & ~was).sum())}, only the original {int((was & ~ok).sum())}; divergence {(first.exp() * (first - v)).sum(1).mean():.4f}')
