"""see.py EYES: the eye of the engine against the reference in numpy"""
import os
import sys, time, ctypes, numpy as np; W0 = os.environ['S'] + '/t/'; sys.path[:0] = [W0 + 'eye/work', W0 + '../big/next/python']
import warnings; warnings.filterwarnings("ignore"); np.seterr(all="ignore")
import zerodram as zd, look, vit
from zerodram.core import library
L = library(); P = ctypes.c_void_p; I = ctypes.c_int; L.zd_eye.argtypes = [P, ctypes.c_char_p]; L.zd_see.argtypes = [P, P, I, I, I, P, P, P]; L.zd_seen.argtypes = [P, ctypes.c_int64, P]; L.zd_picture.argtypes = [P, I, I, P, P]; L.zd_error.restype = ctypes.c_char_p
def opened(path, model=W0 + 'pair/models/qwen4-35b.zdram', memory=4e9):
    m = zd.Model(model, memory=int(memory)); assert not L.zd_eye(m.h, path.encode()), L.zd_error(); return m
def ids(m, rgb, most=1024):
    rgb = np.ascontiguousarray(rgb, 'u1'); size = np.zeros(2, 'i4'); h, w = rgb.shape[:2]; assert not L.zd_see(m.h, rgb.ctypes.data, h, w, most, size.ctypes.data, None, None), L.zd_error()
    v = np.empty(int(size[0] * size[1]), 'i8'); assert not L.zd_see(m.h, rgb.ctypes.data, h, w, most, size.ctypes.data, v.ctypes.data, None), L.zd_error(); return [int(x) for x in v], tuple(int(x) for x in size)
def see(m, rgb, most=1024):
    t = time.time(); i, size = ids(m, rgb, most); t = time.time() - t; v = np.empty((len(i), 2048), 'f4'); assert not L.zd_seen(m.h, i[0], v.ctypes.data), L.zd_error(); return v, size, t
if __name__ == '__main__':
    m = opened(sys.argv[1]); order = np.load(W0 + 'mtpq/order.npy')
    for p, area in [('text/lesson.png', 128), ('pics/violin.png', 144), ('pics/shapes.png', 196), ('pics/penguin.png', 256), ('pics/receipt.png', 256)]:
        rgb = look.bmp(W0 + 'eye/' + p); v, size, t = see(m, rgb, area); t2 = see(m, rgb, area)[2]; w, r, c = vit.see(rgb, most=area * 1024, least=65536); w = w[:, order]; assert size == (r, c), (size, r, c); e = np.sqrt(((v - w) ** 2).sum(1) / (w ** 2).sum(1)); print(f'{p}: {size}, error {np.sqrt(((v - w) ** 2).sum() / (w ** 2).sum()):.4f}, median {np.median(e):.4f}, worst {e.max():.3f}, {t:.3f} s, again {t2:.3f} s', flush=True)
