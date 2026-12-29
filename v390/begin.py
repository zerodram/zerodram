"""begin.py TEXTS.npz TOKEN: every text begins with this token, as all conversations with the model do. A part from the middle of a text gets it in place of its first token. Without it the first tokens of a text have nothing to look at,
and some layers of Muse Glimmer have no other way to know where a text begins. Exit code 0: something was changed."""
import sys

import numpy as np

path, token = sys.argv[1], int(sys.argv[2])
data = dict(np.load(path))
count = 0
for k in 'train', 'test':
    data[k] = data[k].copy()
    count += int((data[k][:, 0] != token).sum())
    data[k][:, 0] = token
print(count, 'texts did not begin at their beginning')
if count:
    np.savez(path, **data)
sys.exit(not count)
