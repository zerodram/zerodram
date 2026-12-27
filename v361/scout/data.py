"""The texts: states and vectors of the model, in the order of its file."""
import os, glob, numpy as np
S = os.environ['S']; D = 2048
def text(folder, name):
    """States of tokens 0 .. T-2, vectors of tokens 1 .. T-1, the tokens, and where the answer begins"""
    k = np.fromfile(f'{folder}/t-{name}.i32', 'i4'); H = np.fromfile(f'{folder}/s-{name}.f32', 'f4').reshape(-1, 4, D); V = np.fromfile(f'{folder}/e-{name}.f32', 'f4').reshape(-1, D)
    T = min(len(H), len(V), len(k)); return H[:T - 1], V[1:T], k, len(np.fromfile(f'{folder}/p-{name}.i32', 'i4'))
ANSWERS = [(S + '/t/mtpq', n) for n in ('foto', 'code', 'tabella', 'story', 'riassunto')]
CAL = sorted((S + '/t/pred/cal', os.path.basename(f)[2:-4]) for f in glob.glob(S + '/t/pred/cal/t-*.i32'))
