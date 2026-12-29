#!/bin/bash
# Muse Glimmer 1.5 on a free graphics card, from nothing to its three files. Every step is left out if its result is there, so it can be started again after an interruption.
#   (bash /content/lab/v390/muse/all.sh > /content/w/muse.log 2>&1 &)
# SIZE: GB of the file. ROWS: texts for the rounding. The layers of the original come from huggingface.co one after the other, twice.
set -e
W=${W:-/content/w} Z=/content/z B=/content/b M=${M:-meta-models/Muse-Glimmer-1.5-30B} SIZE=${SIZE:-8.7} ROWS=${ROWS:-256} R=https://github.com/zerodram/zerodram
mkdir -p $W; step() { echo "== $(date +%H:%M:%S) $*"; }
step sources; [ -d $Z ] && git -C $Z pull -q || git clone -q --depth 1 -b muse $R $Z
[ -f $B/libzerodram.so ] || (cd $Z && ./build.sh $B > $W/build.log 2>&1)
export PYTHONPATH=$Z/python:$Z/tests ZERODRAM_LIBRARY=$B/libzerodram.so ZERODRAM_PROGRAM=$B/zerodram LARGE=$Z/large
python3 -c 'import safetensors, transformers' 2> /dev/null || pip install -q safetensors transformers
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; free -g | sed -n 2p; df -h /content | tail -1
if [ ! -f $W/tested ]; then step test; (cd $Z/tests && python3 -m unittest test_glimmer > $W/test.log 2>&1) || { tail -30 $W/test.log; exit 1; }; grep -a "KL\|far\|OK" $W/test.log; touch $W/tested; fi
cd $Z/large
[ -f $W/texts.npz ] || { step texts; python3 glimmer_texts.py $M $W/texts.npz; }
P="--data $W/texts.npz --statistics $W/statistics.pt --size $SIZE --rows $ROWS"
[ -f $W/statistics.pt ] || { step statistics; python3 glimmer.py statistics $M $P --work $W/states; rm -rf $W/states; }
[ -f $W/parts/whole.pickle ] || { step run; python3 glimmer.py run $M $P --parts $W/parts --after 1 13 25 37 49; }
[ -f $W/muse.zdram ] || { step join; python3 glimmer.py join $M --parts $W/parts --out $W/muse.tmp && mv $W/muse.tmp $W/muse.zdram; }
[ -f $W/muse.scout ] || { step predictor; python3 flash.py $W/muse.zdram $M-assistant $W/parts $W/scout.tmp $M && mv $W/scout.tmp $W/muse.scout; }
[ -f $W/muse-exam.jsonl ] || { step exam; bash $(dirname $0)/../exam.sh $W/muse.zdram $W/muse-exam.jsonl; }
[ -f $W/muse.sieve ] || { step sieve; python3 $(dirname $0)/../words.py $W/texts.npz $W/muse.i32; python3 sieve.py $W/muse.zdram $W/muse.sieve $W/muse.i32 --states 20000; }
step done; ls -l $W/muse.{zdram,scout,sieve}; sha256sum $W/muse.{zdram,scout,sieve}
