"""many.py patch TREE | run WAY N | N way ...: how far every 8th token of a text is from the exact result."""
import os, sys, time, subprocess, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
LIB = {'exact': S + '/t/prof/refbuild', 'processor': S + '/t/prof/manybuild', 'neural': S + '/t/prof/manybuild'}
P = os.path.expanduser(os.environ.get('MODEL', '~/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram')); TAG = os.environ.get('TAG', '')
if sys.argv[1] == 'patch':
    p = sys.argv[2] + '/src/decoder.hpp'; s = open(p).read()
    a = '''                line.push_back({&s, s.n + i, ids[i], i == count - 1 ? hidden : nullptr, s.n + i});
'''
    assert s.count(a) == 1
    s = s.replace(a, a.replace('hidden : nullptr', 'hidden : every8(s.n + i)'))
    a = '    void append(zd_session& s, const int64_t* ids, int count, float* hidden, const int32_t* cancel) {\n'
    assert s.count(a) == 1
    s = s.replace(a, '''    // Only for measurements: every 8th state goes to a file.
    float* every8(int pos) {
        struct Out {
            std::vector<float> v; size_t wide = 0;
            ~Out() { if (const char* f = std::getenv("MANY")) { FILE* o = std::fopen(f, "wb"); std::fwrite(v.data(), 4, v.size(), o); std::fclose(o); } }
        };
        static Out out;
        static const int most = std::getenv("MANYN") ? std::atoi(std::getenv("MANYN")) : 0;
        if (pos >= most || pos % 8 != 7) return nullptr;
        if (out.v.empty()) out.v.resize(size_t(most / 8) * size_t(D));
        return &out.v[size_t(pos / 8) * size_t(D)];
    }
''' + a)
    open(p, 'w').write(s)
    p = sys.argv[2] + '/src/branched.hpp'; s = open(p).read()
    a = 'i == end - 1 ? hidden : nullptr, i});'
    assert s.count(a) == 1
    open(p, 'w').write(s.replace(a, 'i == end - 1 ? hidden : every8(i), i});')); sys.exit()
def logp(x): x = x - x.max(1, keepdims=True); return x - np.log(np.exp(x).sum(1, keepdims=True))
def model():
    import zerodram as zd
    return zd.Model(P, 0, 16 | (64 if os.environ.get('ZERODRAM_NEURAL') else 0), int(os.environ.get('MEMORY', '8590')) * 10**6)
if sys.argv[1] == 'run':
    n = int(sys.argv[3]); m = model()
    import zerodram as zd; zd.power(os.environ.get('POWER', 'auto'))
    ids = m.encode(open(os.environ.get('TEXT', S + '/t/read/pdf.txt')).read()).tolist()
    if not int(os.environ.get('COLD', '0')): m.session(64).append(ids[:8])
    with m.session(n + 8) as s:
        t = time.time(); s.append(ids[:n]); t = time.time() - t
    print('%.2f s, %.0f tokens per second' % (t, n / t)); m.close(); sys.exit()
n = int(sys.argv[1]); f = lambda w: f'{S}/t/ane/many-{TAG}{w}{n}.bin'
for w in sys.argv[2:]:
    if w == 'exact' and os.path.exists(f(w)): continue
    e = dict(os.environ, ZERODRAM_LIBRARY=LIB[w] + '/libzerodram.dylib', MANY=f(w), MANYN=str(n)); e.pop('ZERODRAM_NEURAL', None)
    if w == 'neural': e['ZERODRAM_NEURAL'] = LIB[w] + '/libzerodram_neural.dylib'
    r = subprocess.run([sys.executable, sys.argv[0], 'run', w, str(n)], env=e, capture_output=True, text=True)
    print(w, r.stdout.strip(), '' if not r.returncode else r.stderr[-400:], flush=True)
if 'exact' in sys.argv[2:]:
    m = model(); ids = m.encode(open(os.environ.get('TEXT', S + '/t/read/pdf.txt')).read())[:n + 1]
    h = {w: np.fromfile(f(w), 'f4').reshape(n // 8, -1) for w in sys.argv[2:]}
    at = np.arange(7, n, 8); nxt = ids[np.minimum(at + 1, len(ids) - 1)]
    out = {w: [] for w in h}; loss = {w: [] for w in h}
    for i in range(0, len(at), 32):
        p = logp(m.scores(np.ascontiguousarray(h['exact'][i:i + 32])).astype('f8'))
        for w in h:
            q = logp(m.scores(np.ascontiguousarray(h[w][i:i + 32])).astype('f8'))
            out[w] += list(zip((np.exp(p) * (p - q)).sum(1), p.argmax(1) == q.argmax(1))); loss[w] += list(-q[np.arange(len(q)), nxt[i:i + 32]])
    for w in h:
        k = np.array([a for a, _ in out[w]]); same = np.mean([b for _, b in out[w]])
        print('%-10s KL mean %.5f median %.5f 90%% %.5f 99%% %.5f; same best %.4f; loss %.4f' % (w, k.mean(), np.median(k), np.quantile(k, .9), np.quantile(k, .99), same, np.mean(loss[w])))
