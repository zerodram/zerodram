"""The file of the predictor from the finished weights: write.py IN.pickle OUT.zdram [experts]"""
import os, sys, json, time, pickle, numpy as np
S = os.environ['S']; sys.path[:0] = [S + '/big/next/python']
from zerodram.large import speeds, write_large, expert
t0 = time.time(); m = pickle.load(open(sys.argv[1], 'rb')); print('loaded', round(time.time() - t0, 1), flush=True)
layer = dict(looks=1, half=[m[k + n] for n in '12' for k in 'nzws'] + [m[k] for k in ('ao', 'zo', 'nq', 'nk', 'iq', 'ik')],
             m=[None] + [m[k] for k in ('down1', 'up1', 'main', 'out', 'down2', 'up2', 'router')])
E = len(m['experts']) - 1
o = dict(kv=2, heads=16, head=256, hidden=512, eps=1e-6, top=8, count=E, share=.07, often=m['often'][None, :E + 1], layers=[layer], speed=speeds(1e7, 64),
         norm=m['w0'], input=np.ones(2048, 'f4'), table=m['table'], hybrid=dict(rank=256, keys=1, twins=1, asks=4, reach=512, last=[m[k] for k in ('down0', 'up0', 'n0', 'z0')], grams=None),
         scout=dict(front=m['front'], half=[m[k] for k in ('nh', 'zh', 'ne', 'ze')], words=m['ids'], model=os.environ['M'] + '/qwen4-35b.zdram'))
n = write_large(sys.argv[2], o, (expert(*x) for x in m['experts']), 65536, None, dict(kind='scout', source='Qwen4-35B-A3B', license='Apache-2.0', origin='https://huggingface.co/Qwen/Qwen4-35B-A3B', changes='65,536 of the tokens; trained further with the rounded model; weights rounded and fitted anew', options=m['options']), 6)
print(n, 'bytes', round(time.time() - t0, 1), 's')
