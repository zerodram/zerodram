import os, sys
import numpy as np
T = os.environ['TREE']; sys.path[:0] = [T + '/tests', T + '/python']
import synthetic, zerodram as zd
p = os.environ['OUT'] + '/many.zdram'; m = synthetic.large(p, 12, experts=0, layers=2, hidden=32768); ids = np.random.default_rng(1).integers(0, 1024, 24); want = synthetic.LargeReference(m).run(ids)
with zd.Model(p, 6) as z, z.session(400) as s: a = zd.run([(s, ids)])[0]
print('arm64 against the slow reference: median', np.median(np.abs(a - want).max(1) / np.abs(want).max(1)))
ids.astype('<i8').tofile(p + '.ids'); a.astype('<f4').tofile(p + '.arm')
