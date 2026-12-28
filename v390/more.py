"""more.py OUT.npz ROWS [LONGEST]: answers that gpt-oss-20b has written for others, in the format of the engine. Same contents as those of gen.py. From
https://huggingface.co/datasets/nebius/gpt-oss-20b-Infinity-Instruct-0625 (CC BY 4.0)"""
import os, subprocess, sys, numpy as np, pyarrow.parquet as pq
from tokenizers import Tokenizer
WORK, MODEL = os.environ.get('WORK', '/content/w'), os.environ.get('MODEL', '/content/m'); out, most = sys.argv[1], int(sys.argv[2]); LONGEST = int(sys.argv[3]) if len(sys.argv) > 3 else 700; rng = np.random.default_rng(3); path = os.path.dirname(out) + '/written.parquet'
if not os.path.exists(path): subprocess.run(['curl', '-sSL', '-A', 'LocalAssistant/1.0', '-o', path, 'https://huggingface.co/datasets/nebius/gpt-oss-20b-Infinity-Instruct-0625/resolve/main/data/train-00000-of-00013.parquet'], check=True)
tok = Tokenizer.from_file(MODEL + '/tokenizer.json'); enc = lambda s: tok.encode(s, add_special_tokens=False).ids
FIRST = '<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\n\nReasoning: %s\n\n# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|>'
clean = lambda s: (s or '').replace('<|', '< |')
f = pq.ParquetFile(path); groups = rng.permutation(f.metadata.num_row_groups); texts, total, seen = [], 0, 0
for g in groups:
    rows = f.read_row_group(int(g), columns=['conversation', 'generated_message']).to_pylist(); part = rng.permutation(len(rows))[:max(40, 1200 // len(groups))]
    for i in part:
        talk, answer = rows[i]['conversation'], rows[i]['generated_message']; seen += 1
        if not answer or not answer.get('content') or not talk or talk[-1]['role'] != 'user' or sum(len(x['content'] or '') for x in talk) > 2400: continue
        think = bool(answer.get('reasoning_content')) and rng.random() < .65; p = FIRST % ('medium' if think else 'low')
        for x in talk: p += f"<|start|>developer<|message|># Instructions\n\n{clean(x['content'])}\n\n<|end|>" if x['role'] == 'system' else f"<|start|>user<|message|>{clean(x['content'])}<|end|>" if x['role'] == 'user' else f"<|start|>assistant<|channel|>final<|message|>{clean(x['content'])}<|end|>"
        final = '<|start|>assistant<|channel|>final<|message|>'; p = enc(p + ('<|start|>assistant<|channel|>analysis<|message|>' if think else final)); a = enc((clean(answer['reasoning_content']) + '<|end|>' + final if think else '') + clean(answer['content']) + '<|return|>')
        if len(p) > 420 or len(a) < 20: continue
        texts.append((p, (p + a)[:LONGEST])); total += len(texts[-1][1])
        if total >= most: break
    if total >= most: break
texts = [texts[i] for i in rng.permutation(len(texts))]
np.savez(out, ids=np.concatenate([np.array(x, 'i4') for _, x in texts]), first=np.cumsum([0] + [len(x) for _, x in texts]), prompt=[len(p) for p, _ in texts], kind=['written'] * len(texts))
print(len(texts), 'texts of', seen, 'looked at,', total, 'words,', sum(len(x) - len(p) for p, x in texts), 'by the model; the first begins:', repr(tok.decode(texts[0][1][53:130], skip_special_tokens=False)))
