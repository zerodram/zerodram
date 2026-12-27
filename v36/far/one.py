import runpy, sys
s = open('/private/tmp/claude-501/s/054643510231/scratchpad/t/far/parts.py').read().replace('for name, (make, shape) in M.items():\n', 'for name, (make, shape) in M.items():\n    if name != sys.argv[1]: continue\n').replace('sys.argv[1:]', 'sys.argv[2:]')
exec(compile(s, 'parts', 'exec'))
