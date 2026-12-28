#!/bin/bash
# pairs.sh ROUNDS GAP BUILD...: blocks.py one build after the other, each from a cool chip
export S=/private/tmp/claude-501/s/054643510231/scratchpad; n=$1; g=$2; shift 2
for i in $(seq 1 $n); do for b in "$@"; do
  for k in $(seq 1 90); do t=$($S/temp | cut -d. -f1); [ "$t" -lt 41 ] && break; sleep 1; done
  if pgrep -f "^/Applications/ZeroDRAM.app/Contents/MacOS" > /dev/null; then echo "the app is open"; exit; fi
  /usr/bin/python3 $S/t/mega/blocks.py $S/t/mega/$b $g 4 14000
done; done
