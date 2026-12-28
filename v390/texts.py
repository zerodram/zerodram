"""texts.py TALKS.npz FOLDER: the texts of gen.py as files with numbers of tokens (.i32), for large/flare.py and large/sieve.py. The answers alone, with the beginning of the
chat in front of them, since that is what both files are for"""
import os, sys, numpy as np
d = np.load(sys.argv[1]); os.makedirs(sys.argv[2], exist_ok=True); n = 0
for i, (a, b) in enumerate(zip(d['first'], d['first'][1:])): d['ids'][a:b].astype('<i4').tofile(f'{sys.argv[2]}/{i:04d}.i32'); n += b - a
print(i + 1, 'texts,', n, 'words')
