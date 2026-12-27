import json, re, sys
for l in open(sys.argv[1]):
    m=re.match(r'([\d.]+) state (\{.*\})',l)
    if not m: print(l[:int(sys.argv[2]) if len(sys.argv) > 2 else 160].rstrip()); continue
    d=json.loads(m.group(2)); 
    print(m.group(1), ' '.join(f'{k} {round(d[k]/1e9,2) if d[k]>1e6 else d[k]}' for k in ('process','returned','conversations','read','written') if k in d))
