#!/bin/zsh
# longs.sh ROWS SECONDS "ENV" ...: long.py for each, in turn, from a cool chip
rows=$1; sec=$2; shift 2
for a in "$@"; do for i in {1..90}; do t=$($S/temp | cut -d. -f1); [ $t -lt 42 ] && break; sleep 1; done; echo "== $a, start $($S/temp)"; env ${=a} MODE=auto /usr/bin/python3 $S/t/roles/long.py $rows $sec; done
