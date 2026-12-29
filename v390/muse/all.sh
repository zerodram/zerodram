#!/bin/bash
# Muse Glimmer 1.5 on a free graphics card, from nothing to its three files. Every step is left out if its result is there, so it can be started again after an interruption.
#   (KEEP=NAME/work UNTIL=card bash /content/lab/v390/muse/all.sh > /content/w/muse.log 2>&1 &)
# KEEP, UNTIL: see keep.sh. SIZE: GB of the file. ROWS: texts for the rounding. The layers of the original come from huggingface.co one after the other, twice.
set -e
W=${W:-/content/w/muse} Z=/content/z B=/content/b M=${M:-meta-models/Muse-Glimmer-1.5-30B} SIZE=${SIZE:-8.7} ROWS=${ROWS:-256} R=https://github.com/zerodram/zerodram L=$(cd $(dirname $0)/.. && pwd)
mkdir -p $W; . $L/keep.sh
step sources; [ -d $Z ] && git -C $Z pull -q || git clone -q --depth 1 -b muse $R $Z
[ -f $B/libzerodram.so ] || (cd $Z && ./build.sh $B > $W/build.log 2>&1)
export PYTHONPATH=$Z/python:$Z/tests ZERODRAM_LIBRARY=$B/libzerodram.so ZERODRAM_PROGRAM=$B/zerodram LARGE=$Z/large
python3 -c 'import safetensors, transformers' 2> /dev/null || pip install -q safetensors transformers
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true; free -g | sed -n 2p; df -h /content | tail -1
if [ ! -f $B/tested ]; then step test; (cd $Z/tests && python3 -m unittest test_glimmer > $W/test.log 2>&1) || { tail -30 $W/test.log; exit 1; }; grep -a "KL\|far\|OK" $W/test.log; touch $B/tested; fi
back; cd $Z/large
[ -f $W/texts.npz ] || { step texts; python3 glimmer_texts.py $M $W/texts.npz; keep texts.npz; }
P="--data $W/texts.npz --statistics $W/statistics.pt --size $SIZE --rows $ROWS"
[ -f $W/statistics.pt ] || { step statistics; python3 glimmer.py statistics $M $P --work $W/states; rm -rf $W/states; keep statistics.pt; }
for stop in 18 36 0; do  # so another machine can go on from there
  at=$(ls $W/parts 2> /dev/null | sed -n 's/^state-\([0-9]*\)-X.npy$/\1/p')
  if [ -f $W/parts/whole.pickle ] || [ $stop != 0 -a ${at:-0} -ge $stop ]; then continue; fi
  step "run until ${stop/#0/the end}"; python3 glimmer.py run $M $P --parts $W/parts --after 1 13 25 37 49 --every 18 --stop $stop; keep parts
done
[ -f $W/muse.zdram ] || { step join; python3 glimmer.py join $M --parts $W/parts --out $W/muse.tmp && mv $W/muse.tmp $W/muse.zdram; keep muse.zdram; }
[ -f $W/muse.scout ] || { step predictor; python3 flash.py $W/muse.zdram $M-assistant $W/parts $W/scout.tmp $M && mv $W/scout.tmp $W/muse.scout; keep muse.scout; }
only
[ -f $W/muse.sieve ] || { step sieve; python3 $L/words.py $W/texts.npz $W/muse.i32; python3 sieve.py $W/muse.zdram $W/sieve.tmp $W/muse.i32 --states 20000 && mv $W/sieve.tmp $W/muse.sieve; keep muse.sieve; }
[ -f $W/exam.jsonl ] || { step exam; bash $L/exam.sh $W/muse.zdram $W/exam.tmp && mv $W/exam.tmp $W/exam.jsonl; keep exam.jsonl; }  # one or two words per second with two cores: some hours
wait; step done; ls -l $W/muse.{zdram,scout,sieve}; sha256sum $W/muse.{zdram,scout,sieve}
