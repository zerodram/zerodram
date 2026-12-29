#!/bin/zsh
# One round of the 40 programs and 40 sums for v-05, then two more rounds of the programs for the exact file and for v-05. Cool all the time
export S=${S:?}; cd $S/t/v2 || exit 1
run() { FIRST=$3 ARGS="--power cool" nice -n 5 /usr/bin/python3 exam.py $S/t/rel381/b $2 out/$1 none $4 $5 > out/$1.log 2>&1; tail -1 out/$1.log; $S/temp; date +%T; }
date +%T
run v05 $S/t/v2/v-05.zdram 0 1 py,js,sql,sum
run exact-more $S/t/oss/gpt-oss-20b.zdram 1 3 py,js,sql
run v05-more $S/t/v2/v-05.zdram 1 3 py,js,sql
