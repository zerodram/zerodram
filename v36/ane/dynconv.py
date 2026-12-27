import sys
from mil import *
path, rows, inner, outer = sys.argv[1], *map(int, sys.argv[2:5])
p = Package()
# x [1, inner, 1, rows], w [outer, inner, 1, 1] both from outside
y = p.op('conv', dict(x='x', weight='w', strides=p.ints([1, 1]), pad_type=p.text('valid'), pad=p.ints([0, 0, 0, 0]), dilations=p.ints([1, 1]), groups=p.int(1)), F16, (1, outer, 1, rows), name='y')
p.save(path, {'x': (1, inner, 1, rows), 'w': (outer, inner, 1, 1)}, {'y': (1, outer, 1, rows)})
print(path, rows * inner * outer / 1e9)
