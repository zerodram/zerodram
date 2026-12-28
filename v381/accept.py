"""accept.py FOLDER STEP OUT FILE...: how many of its guesses are the words that gpt-oss has written. With the random numbers of the answer, as the engine does"""
import ctypes, math, os, re, sys, time, numpy as np, zerodram as zd
np.seterr(all='ignore'); S = os.environ['S']; sys.path.insert(0, S + '/t/draft'); from draft import Draft
M64 = (1 << 64) - 1
def mix(seed, n):
    z = (seed + 0x9E3779B97F4A7C15 * (n + 1)) & M64; z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9 & M64; z = (z ^ z >> 27) * 0x94D049BB133111EB & M64; return z ^ z >> 31
def choose(ids, score, seed, position, T=.6, top_p=.95, bold=1.):
    w = np.exp((score.astype('f8') - score[0]) / (T * bold)); total, part, n = w.sum(), 0, 0
    while n < len(w) and (not n or part < top_p * total): part += w[n]; n += 1
    here = mix(int(seed), int(position)); speed = [w[i] / -math.log((mix(here, int(ids[i])) >> 11) * 2.**-53) for i in range(n)]; return int(ids[int(np.argmax(speed))])
def main():
    folder, step, out, *files = sys.argv[1:]; step = int(step); d = Draft(folder); last = np.load(S + '/t/oss/calib.npz')['z'][1].astype('f4'); m = zd.Model(S + '/t/oss/gpt-oss-20b.zdram', None, 0, int(3e9)); zd.power('auto')
    def embed(ids):
        a = np.array(ids, 'i8'); o = np.empty((len(a), 2880), 'f4'); m.dll.zd_embed.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_int, ctypes.c_void_p]; m.dll.zd_embed(m.h, a.ctypes.data, len(a), o.ctypes.data); return o
    mask = embed([d.mask])[0]; t0 = time.time(); keep = {}; runs = [[], []]
    for f in files:
        k = int(re.search(r'-(\d+)\.npz', f)[1]); z = np.load(f); ids, P, x = z['ids'], int(z['prompt']), z['x']; past = d.context(x); at = list(range(P, len(ids) - 8, step)); e = embed(ids[at])
        H = np.concatenate([d.block(np.concatenate([e[i:i + 1], np.repeat(mask[None], 7, 0)]), past, t)[1:] for i, t in enumerate(at)]); top, score = (np.concatenate(v) for v in zip(*(m.select(H[i:i + 128] / last, 40, False) for i in range(0, len(H), 128)))); top, score = top.reshape(len(at), 7, 40), score.reshape(len(at), 7, 40)
        want = np.stack([ids[t + 1:t + 8] for t in at]); best = top[:, :, 0] == want; same = np.array([[choose(top[i, j], score[i, j], k, t + 1 + j) for j in range(7)] for i, t in enumerate(at)]) == want
        five = (top[:, :, :5] == want[..., None]).any(2); keep.update({f'at{k}': np.array(at), f'top{k}': top, f'score{k}': score, f'want{k}': want})
        a, b = np.cumprod(best, 1), np.cumprod(same, 1); runs[0].append(a); runs[1].append(b); print(os.path.basename(f), len(at), 'places; best:', *(f'{v:.2f}' for v in a.mean(0)), f'{1 + a.sum(1).mean():.2f}  same draw:', *(f'{v:.2f}' for v in b.mean(0)), f'{1 + b.sum(1).mean():.2f}  among five', *(f'{v:.2f}' for v in five.mean(0)), flush=True)
    for n, r in zip(('best', 'same draw'), runs): r = np.concatenate(r); print('ALL', len(r), n, *(f'{v:.3f}' for v in r.mean(0)), f'words per pass {1 + r.sum(1).mean():.2f}')
    print(f'{time.time() - t0:.0f} s'); np.savez(out, **keep)
if __name__ == '__main__': main()
