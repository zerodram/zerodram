"""make.py TAG OUT.zdram [LAYERS]: the engine's file with the lighter experts that run.py has kept (save=1). Experts without numbers stay as they were published. The rest is
made by large/gptoss.py. ENGINE: folder of the source with python/ and large/, ZERODRAM_LIBRARY: its library"""
import os, sys, time
ENGINE = os.environ.get('ENGINE', '/content/z'); sys.path[:0] = [ENGINE + '/python', ENGINE + '/large']
import argparse, numpy as np, torch
import gptoss as G
from zerodram.large import JOINT, expert, write_large
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get('WORK', '/content/w'); MODEL = os.environ.get('MODEL', '/content/m')
def light(x, mean):
    """The bytes of an expert from its numbers"""
    parts = []
    for q, k, c, b in (('qa', 'ka', 'ca', 'ab'), ('qb', 'kb', 'cb', 'bb')):
        y, kind, scale, bias = (x[n].numpy() for n in (q, k, c, b)); t = np.where(kind & 15, 2 + (kind >> 4), 0).astype('i2').repeat(4, 0).repeat(32, 1); w = t * (2 * y.astype('i2') + 1)
        if q == 'qa': bias = bias + np.concatenate([mean.astype('f') @ w[:, a:a + 640].astype('f') for a in range(0, w.shape[1], 640)]) * scale
        parts.append((w, kind, scale, bias))
    return expert(*parts, np.zeros(len(parts[0][2]) // 2), joint=True)
def exact(w, l, e, mean):
    parts, p = [], f'model.layers.{l}.mlp.experts.'
    for name in 'gate_up_proj', 'down_proj':
        scales = w.raw(p + name + '_scales', e); code, power, scale = G.codes(w.raw(p + name + '_blocks', e), scales); bias, order = w(p + name + '_bias', e), G.columns(len(code) // 2) if name[0] == 'g' else np.arange(len(code))
        if name[0] == 'g': bias = bias + ((G.CODES[code] * mean).reshape(*scales.shape, 32).sum(2) * 2.**(scales.astype('i4') - 127)).sum(1)
        parts.append((None, (code[order], power[order]), scale[order], bias[order]))
    return expert(*parts, np.zeros(len(parts[0][2]) // 2), joint=True)
def all_experts(w, m, folder, layers):
    with ThreadPoolExecutor(2) as pool:
        for l, part in enumerate(m['layers']):
            x = torch.load(f'{folder}/{l}.pt', map_location='cpu', weights_only=True) if l in layers and os.path.exists(f'{folder}/{l}.pt') else {}; G.log('layer', l, len(x), 'lighter experts')
            for b in pool.map(lambda e: light(x[e], part['z2']) if e in x else exact(w, l, e, part['z2']), range(m['count'])): yield b
if __name__ == '__main__':
    tag, out = sys.argv[1:3]; layers = [int(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else range(24); w = G.Weights(MODEL); seen = dict(np.load(HERE + '/inputs.npz')); o = argparse.Namespace(fine=.01, last=.03, first=.015, cache=8, positions=131072); queue = [x for l in range(24) for x in [*(torch.load(f'{WORK}/out/{tag}/{l}-looks.pt', map_location='cpu', weights_only=True) if os.path.exists(f'{WORK}/out/{tag}/{l}-looks.pt') else (None, None)), None]]; plain = G.even
    def even(w, fine, least=0.):
        """The matrices of the attention with the numbers of dense.py, the others as before"""
        x = queue.pop(0); return plain(w, fine, least) if x is None else (x['q'].numpy(), x['kind'].numpy(), x['c'].numpy() / 4 * np.sqrt((w.astype('d')**2).sum(0)) / x['size'].numpy())
    G.even = even; m = G.model(w, o, seen); m['ways'] |= JOINT
    from zerodram.text import from_openai
    size = write_large(out, m, all_experts(w, m, f'{WORK}/out/{tag}', layers), o.positions, from_openai(w.folder / 'tokenizer.json'), dict(name='gpt-oss-20b', license='Apache-2.0', origin='https://huggingface.co/openai/gpt-oss-20b')); G.log(f'{out}: {size / 1e9:.2f} GB')
