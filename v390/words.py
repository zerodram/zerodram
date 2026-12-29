"""words.py TEXTS.npz OUT.i32 [TOKENIZER.json]: sample texts for large/sieve.py, as numbers of tokens. TOKENIZER.json: that of MiniCPM5, whose tokens have other numbers in our file"""
import sys, numpy as np
x = np.load(sys.argv[1]); ids = x['train'][-40:]
if len(sys.argv) > 3: from zerodram.text import from_minicpm; ids = from_minicpm(sys.argv[3])[1][ids]
ids.astype('<i4').tofile(sys.argv[2]); print(ids.shape)
