"""states.py MODEL OUT COUNT FILES...: states after the last layer for real answers (i32 files of tokens, or npz of gen.py); and the table"""
import ctypes, os, sys, time, numpy as np, zerodram as zd
model, out, count, *files = sys.argv[1:]; m = zd.Model(model, 0, 64, int(8.59e9)); zd.power('full'); H, I = [], []; t0 = time.time(); n = 0
for f in files:
    if f.endswith('.npz'): z = np.load(f); ids, P = z['ids'], int(z['prompt'])
    else: ids = np.fromfile(f, 'i4'); P = np.fromfile(f.replace('/t-', '/p-'), 'i4').size
    ids = ids.tolist(); s = m.session(len(ids) + 8); P > 1 and s.append(ids[:P])
    for a in range(P, len(ids), 256): h = zd.run([(s, ids[a:a + 256])])[0]; H.append(np.array(h)); I.append(len(h)); n += I[-1]
    s.close()
    if n >= int(count): break
H = np.concatenate(H); print(H.shape, f'{time.time() - t0:.0f} s'); np.save(out + '.states.npy', H.astype('f4'))
if not os.path.exists(out + '.table.npy'):
    V, D = m.vocab, m.dim; W = np.empty((V, D), 'f4'); T = np.empty(V, 'u4'); f = m.dll.zd_rows; f.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]; f(m.h, 0, V, W.ctypes.data, T.ctypes.data); np.save(out + '.table.npy', W); np.save(out + '.token.npy', T); print(W.shape, f'{time.time() - t0:.0f} s')
