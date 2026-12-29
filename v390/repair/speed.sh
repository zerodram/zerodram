#!/bin/zsh
# The repaired gpt-oss and the exact one, in an open server with eight questions each, in the order A B B A
: ${S:?the folder with the builds and the models}
B=$S/t/rel381/b
for x in A B B A; do
  [ $x = A ] && M=$S/t/v2/v-15.zdram || M=$S/t/oss/gpt-oss-20b.zdram
  for i in {1..20}; do [ ${$($S/temp)[1]%.*} -lt 42 ] && break; sleep 6; done
  echo "== $x $(basename $M) $(date +%T) $($S/temp)"
  /usr/bin/python3 $S/t/fast/eight.py $B $M --no-sieve --no-scout
done
