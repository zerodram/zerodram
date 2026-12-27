# heap.sh BUILD CHARS: which small allocations a long text leaves
P=8794; ZERODRAM_CACHE=$S/t/byhand/cache39 MallocStackLogging=lite $S/big/$1/zerodram serve "$M/qwen4-35b.zdram" --memory 4500 --port $P --power auto --readings 0 > $S/t/far/serve3.log 2>&1 &
pid=$!; for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:$P/health > /dev/null && break; sleep 1; done; sleep 1
/usr/bin/python3 - $P $2 <<'PY'
import json, sys, urllib.request
S = '/private/tmp/claude-501/s/054643510231/scratchpad'; text = open(S + '/t/prof/public.txt').read()[100000:100000 + int(sys.argv[2])]
r = urllib.request.Request(f'http://127.0.0.1:{sys.argv[1]}/v1/chat/completions', json.dumps(dict(messages=[dict(role='user', content=text + '\n\nWhat are these files? Answer in detail.')], temperature=0, max_tokens=20, reasoning_effort='low', user='x')).encode(), {'Content-Type': 'application/json'})
j = json.load(urllib.request.urlopen(r, timeout=600)); print(j['usage']['prompt_tokens'], j['usage']['completion_tokens'], {k: round(v) for k, v in j['zerodram'].items() if k in ('first_ms', 'total_ms')})
PY
sleep 1; heap -s $pid 2>/dev/null | grep -v "^$" | head -40 | cut -c1-150; echo ======; malloc_history $pid -allBySize 2>/dev/null | grep -E "calls? for|allocs? for|bytes" | head -14 | cut -c1-900
kill $pid; wait $pid 2>/dev/null; rm -rf $S/t/byhand/cache39
