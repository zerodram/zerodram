"""progress.py PORT N: when the progress of reading N letters comes"""
import http.client, json, sys, time
S='/private/tmp/claude-501/s/054643510231/scratchpad'
t=open(S+'/t/read/pdf.txt').read(); n=int(sys.argv[2]); at=int(sys.argv[3])
c=http.client.HTTPConnection('127.0.0.1', int(sys.argv[1])); t0=time.time()
c.request('POST','/v1/chat/completions',json.dumps({'messages':[{'role':'user','content':t[at:at+n]}],'continue_final_message':True,'max_tokens':0,'stream':True,'stream_options':{'include_progress':True},'store':False}),{'Content-Type':'application/json'}); r=c.getresponse(); out=[]
for l in r:
    if l.startswith(b'data: {'):
        j=json.loads(l[6:]); p=j.get('progress')
        if p: out.append(f"{time.time()-t0:.1f}:{p['done']/p['total']:.2f}")
print(f'{time.time()-t0:.2f} s', ' '.join(out))
