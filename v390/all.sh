#!/bin/bash
# all.sh TAG SIGMA SIGMA-OF-THE-ATTENTION [name=value ..]: rounds everything, writes the file, and lets the engine read some of the test texts with it
set -e; cd "$(dirname "$0")"; export ENGINE=${ENGINE:-/content/z} ZERODRAM_LIBRARY=${ZERODRAM_LIBRARY:-/content/b/libzerodram.so} WORK=${WORK:-/content/w}
python3 run.py $1 $2 attn=$3 save=1 "${@:4}"
python3 make.py $1 $WORK/$1.zdram
python3 try.py $WORK/$1.zdram 6 $1
