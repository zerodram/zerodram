import sys
sys.argv = ['x', sys.argv[1]]
exec(open('events.py').read().split("if __name__ == '__main__':")[0])
raw_, learned = prepare(0), prepare(1 / 8)
print('tokens', T, 'layers ahead in the log', FAR)
print('as it is, 3     ', run(raw_, z0=(-9,) * 3)); print('raw, 6          ', run(raw_, z0=(-9,) * 6))
print('learned 3       ', run(learned, z0=(-9,) * 3)); print('no forecasts    ', run(learned, z0=(99,)))
for many in 1, 2, 3, 4, 6:
    for z in 1, 1.5, 2, 2.5: print('learned, %d layers, z0 %g' % (many, z), run(learned, z0=(z,) * many))
