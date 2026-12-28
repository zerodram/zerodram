"""gen.py OUT.npz TOKENS [BATCH]: gpt-oss-20b answers questions in the format of the engine, many at a time. What it writes is what its experts will get. Own questions, and
first messages of oasst2 (Apache-2.0) in eight languages. OUT: ids, first (where every text begins), prompt (tokens before the answer), kind"""
from oss import *
from tokenizers import Tokenizer
out, most = sys.argv[1], int(sys.argv[2]); BATCH = int(sys.argv[3]) if len(sys.argv) > 3 else 72; LONG = 550; ROOM = 800; rng = np.random.default_rng(11)
tok = Tokenizer.from_file(MODEL + '/tokenizer.json'); enc = lambda s: tok.encode(s, add_special_tokens=False).ids; STOP = set(enc('<|return|><|call|>'))
FIRST = '<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\n\nReasoning: %s\n\n# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|>'
ORDERS = ['Rispondi in italiano.', 'Rispondi in modo breve.', 'Do not use emojis.', 'Answer in the language of the user. Be precise and brief.', 'Sei un tutor paziente: spiega passo per passo.', 'You are a senior engineer. Give complete code.', 'Usa tabelle quando servono, niente emoji.']
def prompt(q, e, order=None): return enc(FIRST % ('low' if e == 'none' else e) + (f'<|start|>developer<|message|># Instructions\n\n{order}\n\n<|end|>' if order else '') + f'<|start|>user<|message|>{q}<|end|><|start|>assistant<|channel|>' + ('final' if e == 'none' else 'analysis') + '<|message|>')
own = [q for line in open(HERE + '/questions.txt', encoding='utf8') for q in [line.strip().replace('\\n', '\n')] if q]
def oasst():
    import pandas as pd; path = WORK + '/oasst2.parquet'
    if not os.path.exists(path): subprocess.run(['curl', '-sSL', '-A', 'LocalAssistant/1.0', '-o', path, 'https://huggingface.co/datasets/OpenAssistant/oasst2/resolve/main/data/train-00000-of-00001-88ba0162028a73fc.parquet'], check=True)
    d = pd.read_parquet(path, columns=['parent_id', 'text', 'lang', 'role', 'deleted']); d = d[d.parent_id.isna() & (d.role == 'prompter') & ~d.deleted.astype(bool)]; got = []
    for lang, n in dict(it=60, en=90, es=40, fr=40, de=40, ru=30, zh=30, **{'pt-BR': 20}).items(): x = d[d.lang == lang].text.tolist(); x = [t for t in dict.fromkeys(x) if 12 < len(t) < 1500]; got += [x[i] for i in rng.permutation(len(x))[:n]]
    return got
Q = [(q, 'own') for q in own]; more = [(q, 'oasst') for q in oasst()]; log(len(own), 'own questions,', len(more), 'others'); Q = [x for i, x in enumerate(Q)] + more; Q = [Q[i] for i in rng.permutation(len(Q))]; levels = ['none', 'low', 'medium']
todo = [(prompt(q, levels[(i + i // 3) % 3], ORDERS[rng.integers(len(ORDERS))] if rng.random() < .3 else None), k) for i, (q, k) in enumerate(Q)]; todo = [(p, k) for p, k in todo if len(p) < ROOM - LONG]; todo.reverse()
f = Files(); layers = [Layer(f, l) for l in range(L)]; emb = f.raw('model.embed_tokens.weight'); last = Last(f)
for a in layers:
    for x in 'qkvo': a.W[x] = a.W[x].half()
log('loaded,', f'{free():.1f} GB free'); B = BATCH; KK = [torch.zeros(B, KV, WINDOW if l % 2 == 0 else ROOM, HD, dtype=F16, device=dev) for l in range(L)]; VV = [torch.zeros_like(x) for x in KK]; log(f'{free():.1f} GB free with the memory of the texts')
def step(ids, pos):
    """One word of every text"""
    x = emb[ids].to(dev).float(); p = torch.from_numpy(pos).to(dev); every = torch.arange(B, device=dev)
    for a, K_, V_ in zip(layers, KK, VV):
        T = K_.shape[2] if a.l % 2 == 0 else int(pos.max()) + 1; y = (unit(x) * a.n1).half(); q, k, v = ((y @ a.W[n]).float() + a.b[n] for n in 'qkv'); q, k = rope(q.view(B, HE, HD), p), rope(k.view(B, KV, HD), p); slot = p % K_.shape[2]; K_[every, :, slot] = k.half(); V_[every, :, slot] = v.view(B, KV, HD).half()
        s = q.half().view(B, KV, 8, HD) @ K_[:, :, :T].transpose(2, 3) / 8; hide = torch.arange(T, device=dev)[None] > p[:, None]; s = torch.cat([s.float().masked_fill(hide[:, None, None], -1e30), a.sink.view(1, KV, 8, 1).expand(B, KV, 8, 1)], 3).softmax(3)[..., :-1]; z = (s.half() @ V_[:, :, :T]).reshape(B, -1); x = x + (z @ a.W['o']).float() + a.b['o']
        c = unit(x) * a.n2; best, share, _ = choose(a, c); order = torch.argsort(best.reshape(-1), stable=True); count = torch.bincount(best.reshape(-1), minlength=E).cpu().numpy(); at = np.concatenate([[0], np.cumsum(count)]); row = order // TOP; w = share.reshape(-1)[order][:, None]; X = c[row].half(); res = torch.empty(len(row), D, device=dev)
        for e in np.flatnonzero(count):
            i, j = at[e], at[e + 1]; A = unpack(a.part[0][0][e], a.part[0][1][e]); h = hidden((A @ X[i:j].T).T.float()[:, ORDER] + a.bias[0][e]).half(); res[i:j] = (unpack(a.part[1][0][e], a.part[1][1][e]) @ h.T).T.float() + a.bias[1][e]
        x.index_add_(0, row, res * w)
    return last.scores(x)
pos = np.zeros(B, 'i8'); live = [None] * B; ids = np.zeros(B, 'i8'); done = []; total = made = 0; gen = torch.Generator(dev).manual_seed(5); said = 0; n = 0
while True:
    for b in range(B):
        if live[b] is None and todo and total + made < most: p, k = todo.pop(); live[b] = dict(p=p, k=k, out=[]); pos[b] = 0; ids[b] = p[0]
    if not any(live): break
    s = step(torch.from_numpy(ids), pos); v, i = (s / .7).topk(64, 1); p = v.softmax(1); p[p.cumsum(1) - p > .95] = 0; pick = i.gather(1, torch.multinomial(p, 1, generator=gen))[:, 0].cpu().numpy(); n += 1; made = 0
    for b, x in enumerate(live):
        if x is None: pos[b] = 0; continue
        pos[b] += 1
        if pos[b] < len(x['p']): ids[b] = x['p'][pos[b]]; continue
        ids[b] = pick[b]; x['out'].append(int(pick[b])); made += len(x['p']) + len(x['out'])
        if int(pick[b]) in STOP or len(x['out']) >= LONG: done.append(x); total += len(x['p']) + len(x['out']); live[b] = None
    if n == 5 or n % 100 == 0: log(n, 'steps', total, 'tokens of', len(done), 'texts, live', sum(x is not None for x in live), '|', repr(tok.decode(done[-1]['out'][-30:], skip_special_tokens=False))[-120:] if done else '')
    if n % 200 == 0 or not todo: np.savez(out, ids=np.concatenate([np.array(x['p'] + x['out'], 'i4') for x in done] or [np.zeros(0, 'i4')]), first=np.cumsum([0] + [len(x['p']) + len(x['out']) for x in done]), prompt=[len(x['p']) for x in done], kind=[x['k'] for x in done]) if n % 200 == 0 else None
np.savez(out, ids=np.concatenate([np.array(x['p'] + x['out'], 'i4') for x in done]), first=np.cumsum([0] + [len(x['p']) + len(x['out']) for x in done]), prompt=[len(x['p']) for x in done], kind=[x['k'] for x in done]); log(len(done), 'texts,', total, 'tokens,', sum(len(x['out']) for x in done), 'written by the model')
