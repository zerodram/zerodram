import sys, os, numpy as np
sys.path[:0] = ['/private/tmp/claude-501/s/054643510231/scratchpad/big/next/tests', '/private/tmp/claude-501/s/054643510231/scratchpad/big/next/python']
import hybrids, zerodram as zd
from test_neural import tokens, HYBRIDS
hybrids.hybrid('/private/tmp/claude-501/s/054643510231/scratchpad/t/small/mixed.zdram', 60, share=.2, calm=True, positions=4096, **HYBRIDS['mixed'])
ids = tokens(5, 708).tolist()
with zd.Model('/private/tmp/claude-501/s/054643510231/scratchpad/t/small/mixed.zdram', 3, 64, 0) as m, m.session(len(ids)) as s:
    s.append(ids[:700]); print('after 700:', m.stats()['neural'])
    for i in ids[700:]: s.append([i])
    print('after 8 more:', m.stats()['neural'])
    s.rewind(670); print('rewound'); s.append(ids[670:]); print('after the end:', m.stats()['neural'])
