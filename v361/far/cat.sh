# cat.sh BUILD: categories of the memory before, during and after a document of 50 pages
P=8793; ZERODRAM_CACHE=$S/t/byhand/cache38 $S/big/$1/zerodram serve "$M/qwen4-35b.zdram" --memory 8590 --port $P --power auto --readings 4000 > $S/t/far/serve2.log 2>&1 &
pid=$!; for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:$P/health > /dev/null && break; sleep 1; done; sleep 1
show() { footprint -p $pid 2>/dev/null | awk '/MB|KB/ && NF > 5' | sort -k1 -n -r | head -${2:-9} | cut -c1-110 | sed "s/^/$1 /"; }
show before
/usr/bin/python3 - $P > $S/t/far/ask.txt <<'PY' &
import json, sys, urllib.request
S = '/private/tmp/claude-501/s/054643510231/scratchpad'; text = open(S + '/t/prof/public.txt').read()[100000:192000]
r = urllib.request.Request(f'http://127.0.0.1:{sys.argv[1]}/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text + '\n\nWhat are these files? Answer in detail.')], temperature=0, max_tokens=420, reasoning_effort='low', user='x')).encode(), {'Content-Type': 'application/json'})
j = json.load(urllib.request.urlopen(r, timeout=600)); print(j['usage']['prompt_tokens'], j['usage']['completion_tokens'], {k: round(v) for k, v in j['zerodram'].items() if k in ('first_ms', 'total_ms')})
PY
q=$!; sleep 35; show during; sleep 27; show after 14; vmmap -summary $pid 2>/dev/null | grep -E "MALLOC|VM_ALLOCATE|IOSurface|Stack|mapped|TOTAL|IOAccel|REGION|__DATA " | cut -c1-130; wait $q; cat $S/t/far/ask.txt; kill $pid; wait $pid 2>/dev/null; rm -rf $S/t/byhand/cache38
