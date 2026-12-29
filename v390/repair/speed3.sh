#!/bin/zsh
# speed3.sh: the repaired file with its quick choice of words, the exact one with its own, in an open server with eight questions each (A B A)
export S=/private/tmp/claude-501/s/054643510231/scratchpad
mkdir -p $S/t/v2/exact; [ -e $S/t/v2/exact/gpt-oss-20b.zdram ] || { ln -s $S/t/oss/gpt-oss-20b.zdram $S/t/v2/exact/gpt-oss-20b.zdram; ln -s "$HOME/Library/Application Support/ZeroDRAM/models/gpt-oss-20b.sieve" $S/t/v2/exact/gpt-oss-20b.sieve; }
for x in A B A; do
  [ $x = A ] && M=$S/t/v2/final/gpt-oss-20b-fast.zdram || M=$S/t/v2/exact/gpt-oss-20b.zdram
  for i in {1..25}; do [ ${$($S/temp)[1]%.*} -lt 43 ] && break; sleep 6; done
  echo "== $x $(basename $M) $(date +%T) $($S/temp)"
  /usr/bin/python3 $S/t/fast/eight.py $S/t/rel381/b $M --no-scout
done
