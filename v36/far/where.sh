# where.sh: what the server keeps in memory before and after a long text
P=8791; $S/big/finalbuild/zerodram serve "$M/qwen4-35b.zdram" --memory 8590 --port $P --power auto --readings 1000 > $S/t/far/serve.log 2>&1 &
pid=$!; for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:$P/health > /dev/null && break; sleep 1; done
show() { curl -s http://127.0.0.1:$P/engine | /usr/bin/python3 -c "import json,sys; m=json.load(sys.stdin)['memory']; print('$1', {k: round(v/1e6, 1) if isinstance(v, (int, float)) else v for k, v in m.items()})"; footprint -p $pid 2>/dev/null | awk '/MB|KB/ && !/phys|Footprint/ {print $1,$2,$NF,$(NF-1)}' | head -14 > $S/t/far/foot.$1; }
ask() { /usr/bin/python3 - "$1" "$2" <<'PY'
import json, sys, urllib.request
n, tokens = int(sys.argv[1]), int(sys.argv[2]); S = '/private/tmp/claude-501/s/054643510231/scratchpad'
text = open(S + '/t/prof/public.txt').read()[:n]
r = urllib.request.Request('http://127.0.0.1:8791/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text + '\n\nWhat is this? Answer in detail.')], temperature=0, max_tokens=tokens)).encode(), {'Content-Type': 'application/json'})
j = json.load(urllib.request.urlopen(r, timeout=600)); print(j['usage'], str(j.get('zerodram'))[:300])
PY
}
show start; ask 200 150; show short; ask 34000 150; show long1; sleep 5; show long1b; ask 60000 100; show long2; sleep 4; show long2b
footprint -p $pid 2>/dev/null > $S/t/far/foot.all; kill $pid; wait $pid 2>/dev/null
