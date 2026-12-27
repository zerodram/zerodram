import sys, json, os, subprocess, numpy as np
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path[:0] = [S + '/big/next/tests', S + '/big/next/python']
import synthetic, hybrids
p = S + '/t/learn/hybrid'
if not os.path.exists(p):
    hybrids.hybrid(p, 2, calm=True, text=synthetic.tokenizer(np.random.default_rng(3))[0])
import test_program
Q = test_program.Program.questions if hasattr(test_program.Program, 'questions') else None
Q = Q or [('abc', ('--temperature', '0', '--seed', '1'))]
for prog in sys.argv[1:]:
    for limit in (('--memory', '3'), ('--memory', '3', '--threads', '5')):
        t = [0] * 6; ms = 0
        for q, o in Q:
            r = json.loads(subprocess.run([prog, 'run', p, '--json', '--max-tokens', '100', '--context', '300', *o, *limit, '--draft', p, q], capture_output=True).stdout)
            for i, k in enumerate(('tokens', 'passes', 'guessed', 'right', 'drafted', 'drafted_right')): t[i] += r[k]
            ms += r['tokens'] / r['tokens_per_second'] * 1e3
        print(prog.split('/')[-2], limit, dict(zip(('tokens', 'passes', 'guessed', 'right', 'drafted', 'drafted_right'), t)), f'{ms:.1f} ms')
