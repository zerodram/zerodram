#!/bin/bash
# powerboth.sh "UNITS NEONS ROWS" ...: speed, and the power of the whole computer over the last seconds
S=${S:?the folder of the scratch files}; cd $S/t/sme1/two
M="$HOME/Library/Application Support/ZeroDRAM/models/${MODEL:-qwen4-35b}.zdram"; export ZERODRAM_CACHE=$S/t/small/cache
for a in "$@"; do
  set -- $a
  $S/t/watt/smc2 13.5 1 > wb.$$ & q=$!
  ${T:-./both} "$M" time $1 $2 11 1000 $3 > pb.$$
  wait $q
  grep -v mean wb.$$ | head -12 | tail -6 | awk -v r="$(tail -1 pb.$$)" '{s+=$2;n++} END{match(r, /[0-9.]+ passes/); f=substr(r, RSTART, RLENGTH-7); w=s/n; printf("%s | whole computer %.1f W, %.3f J a pass without the rest\n", r, w, (w-1)/f)}'
  sleep 4
done; rm -f pb.$$ wb.$$; $S/temp | head -1
