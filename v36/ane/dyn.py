import sys
from mil import *
path, E, rows, inner, outer = sys.argv[1], *map(int, sys.argv[2:6])
p = Package()
y = p.op('matmul', dict(x='x', y='w', transpose_x=p.flag(False), transpose_y=p.flag(False)), F16, (1, E, rows, outer), name='y')
p.save(path, {'x': (1, E, rows, inner), 'w': (1, E, inner, outer)}, {'y': (1, E, rows, outer)})
print(path, E * rows * inner * outer / 1e9)
