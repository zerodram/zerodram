#!/bin/bash
# again.sh TOKENS [BUILD...]: the profile of a sweep. env as long38.py
export S=/private/tmp/claude-501/s/054643510231/scratchpad; N=$1; shift
(sleep 3; bash $S/t/guard.sh long38.py) > /dev/null 2>&1 &
$S/temp
for b in "$@"; do STORE=0 SHOW=60 SCOUT=0 perl -e 'alarm 100; exec @ARGV' /usr/bin/python3 $S/t/mega/long38.py $S/t/mega/$b $N ${WORDS:-4} 2>&1 | sed -n 2,3p; grep "PROF\|DETAIL" $S/t/mega/long38.err | cut -c1-360; done
