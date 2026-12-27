S=/private/tmp/claude-501/s/054643510231/scratchpad
M="$HOME/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram"
for z in 1024 4096 1024 4096; do
  for i in $(seq 60); do [ "$($S/temp | cut -d. -f1)" -lt 42 ] && break; sleep 5; done
  a=$($S/temp)
  ZR=$z $S/big/readbuild/zerodram run "$M" --local --memory 8590 --power auto --max-tokens 1 --temperature 0 --json "$(cat $S/t/read/ask.txt)" > $S/t/read/a$z.txt 2>&1
  echo "$z $(grep -ao '"first_ms":[0-9.]*\|"experts_read":[0-9]*' $S/t/read/a$z.txt | tr '\n' ' ') before: $a after: $($S/temp)"
done
