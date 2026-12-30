#!/bin/bash
# [FIRST=1 ROUNDS=3] exam.sh MODEL.zdram OUT.jsonl: lets a new file write eight answers in Italian and 40 small programs, which are run. Only on a machine that is thrown away afterwards. A file that fails here is not published
$ZERODRAM_PROGRAM serve $1 --port 18181 --readings 0 < /dev/null > /dev/null 2>&1 & p=$!
for i in $(seq 120); do curl -sf http://127.0.0.1:18181/health > /dev/null && break; sleep 1; done
python3 -W ignore $(dirname $0)/mini/ask.py 18181 $2 ${ROUNDS:-1}; r=$?; kill $p; exit $r
