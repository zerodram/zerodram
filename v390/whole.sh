#!/bin/bash
# whole.sh MODEL (without .zdram): the rest of the exam for a file that has passed its first 40 programs: 40 sums, five more answers in Italian, and two more rounds of the programs.
# sums.jsonl and more.jsonl land beside the model, and in KEEP (see keep.sh). What is there is not done again. A model that writes one word per second needs five hours.
L=$(cd $(dirname $0) && pwd); W=$(dirname $1); . $L/keep.sh
[ -f $1.zdram ] || { echo "$1.zdram is missing"; exit 1; }
[ -f $W/sums.jsonl ] || { step "sums: $(basename $1)"; rm -f $W/sums.tmp; python3 $L/arithmetic.py $1.zdram $W/sums.tmp && mv $W/sums.tmp $W/sums.jsonl && keep sums.jsonl; }
[ -f $W/more.jsonl ] || { step "two more rounds: $(basename $1)"; rm -f $W/more.tmp; FIRST=1 ROUNDS=3 bash $L/exam.sh $1.zdram $W/more.tmp && mv $W/more.tmp $W/more.jsonl && keep more.jsonl; }
wait
