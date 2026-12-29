#!/bin/zsh
# speed2.sh OUT MODEL...: eight questions each in an open server
: ${S:?the folder with the builds and the models}
for M in $@; do
  for i in {1..25}; do [ ${$($S/temp)[1]%.*} -lt 42 ] && break; sleep 6; done
  echo "== $(basename $M) $(date +%T) $($S/temp)"
  /usr/bin/python3 $S/t/fast/eight.py $S/t/rel381/b $M --no-sieve --no-scout
done
