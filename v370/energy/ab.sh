#!/bin/zsh
# ab.sh ROWS SECONDS "ENV T" ...: steady.py for each, twice, in turn; waits until the chip is cool before each
rows=$1; sec=$2; shift 2
for turn in 1 2; do for a in "$@"; do
  for i in {1..40}; do t=$($S/temp | cut -d. -f1); [ $t -lt 46 ] && break; sleep 1; done
  e=(${=a}); T=${e[-1]}; e[-1]=(); echo -n "[$a] "; env $e X=1 /usr/bin/python3 $S/t/roles/steady.py $T 2 $rows $sec 2>&1 | grep "^threads\|rror" | cut -c8-200
done; done
