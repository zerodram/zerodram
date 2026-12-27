import re,collections
d=collections.defaultdict(list)
for l in open('/private/tmp/claude-501/s/054643510231/scratchpad/t/ane/calls.txt'):
    m=re.match(r'call \d+: k (\d+) panels (\d+), rms (\S+), error of the processor (\S+), of the neural engine (\S+)',l)
    if m: d[m[1]+'x'+str(int(m[2])*32)].append((float(m[4]),float(m[5])))
for k,v in d.items(): print(k,len(v),'processor mean %.5f max %.5f'%(sum(a for a,_ in v)/len(v),max(a for a,_ in v)),'neural mean %.5f max %.5f'%(sum(b for _,b in v)/len(v),max(b for _,b in v)))
