# app.sh BUILD: a document of 50 pages as the app reads it, with thoughts, and the memory every second
P=8792; ZERODRAM_CACHE=$S/t/byhand/cache37 $S/big/$1/zerodram serve "$M/qwen4-35b.zdram" --memory 8590 --port $P --power auto --readings 4000 > $S/t/far/serve.log 2>&1 &
pid=$!; ( while sleep 1; do pgrep -f "^/Applications/ZeroDRAM.app/Contents/MacOS" > /dev/null && kill $pid && break; kill -0 $pid 2>/dev/null || break; done ) & for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:$P/health > /dev/null && break; sleep 1; done
( for i in $(seq 1 ${SECS:-200}); do curl -s -m 2 http://127.0.0.1:$P/engine | /usr/bin/python3 -c "import json,sys; m=json.load(sys.stdin)['memory']; print(round(m['process']/1e6), end=' ')"; sleep .5; done ) > $S/t/far/line.txt & poll=$!
/usr/bin/python3 - $P "${TO:-192000}" <<'PY'
import json, sys, urllib.request
S = '/private/tmp/claude-501/s/054643510231/scratchpad'; text = open(S + '/t/prof/public.txt').read()[100000:int(sys.argv[2])]
def ask(messages, n):
    r = urllib.request.Request(f'http://127.0.0.1:{sys.argv[1]}/v1/chat/completions', json.dumps(dict(messages=messages, temperature=0, max_tokens=n, reasoning_effort='low', user='x')).encode(), {'Content-Type': 'application/json'})
    j = json.load(urllib.request.urlopen(r, timeout=600)); print(j['usage']['prompt_tokens'], j['usage']['completion_tokens'], {k: round(v) for k, v in j['zerodram'].items() if k in ('first_ms', 'total_ms')}); return j['choices'][0]['message']['content']
ask([dict(role='user', content=text + '\n\nWhat are these files? Answer in detail.')], 500)
PY
kill $poll; cat $S/t/far/line.txt; echo; curl -s http://127.0.0.1:$P/engine | /usr/bin/python3 -c "import json,sys; m=json.load(sys.stdin)['memory']; print('$1 at the end', round(m['process']/1e6, 1), 'peak', round(m['process_peak']/1e6, 1))"; kill $pid; wait $pid 2>/dev/null; rm -rf $S/t/byhand/cache37
