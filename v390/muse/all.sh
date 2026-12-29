#!/bin/bash
# Muse Glimmer 1.5 on a free graphics card, from nothing to its three files. Every step is left out if its result is there, so it can be started again after an interruption.
#   (KEEP=NAME/work UNTIL=card bash /content/lab/v390/muse/all.sh > /content/w/muse.log 2>&1 &)
# On Kaggle: see place.sh. KEEP, UNTIL: see keep.sh. SIZE: GB of the file. ROWS: texts for the rounding. The layers of the original come from huggingface.co one after the other, twice.
set -e
L=$(cd $(dirname $0)/.. && pwd); . $L/place.sh; W=${W:-$ROOT/w/muse} M=${M:-meta-models/Muse-Glimmer-1.5-30B} SIZE=${SIZE:-8.7} ROWS=${ROWS:-256}
mkdir -p $W; . $L/keep.sh; . $L/start.sh
begin test_glimmer 'KL\|^far\|^OK'
back; cd $Z/large
[ -f $W/texts.npz ] || { step texts; python3 glimmer_texts.py $M $W/texts.npz; keep texts.npz; }
if python3 $L/begin.py $W/texts.npz 200000; then keep texts.npz; fi
[ -f $W/states/all.pt ] || rm -rf $W/states  # 28 GB of an earlier attempt
[ -f $W/looked ] || { step look; python3 $L/muse/look.py $M $W/texts.npz $W/look && touch $W/looked; rm -rf $W/look; }
P="--data $W/texts.npz --statistics $W/statistics.pt --size $SIZE --rows $ROWS"
[ -f $W/statistics.pt ] || { step statistics; python3 glimmer.py statistics $M $P --work $W/states; keep statistics.pt; rm -rf $W/states; }
made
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
