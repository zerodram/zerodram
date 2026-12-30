#!/bin/bash
# Muse Glimmer 1.5 on a free graphics card, from nothing to its three files. Every step is left out if its result is there, so it can be started again after an interruption.
#   (KEEP=NAME/work UNTIL=card bash /content/lab/v390/muse/all.sh > /content/w/muse.log 2>&1 &)
# On Kaggle: see place.sh. KEEP, UNTIL: see keep.sh. SIZE: GB of the file. ROWS: texts for the rounding. SUMS: seconds for the exam in arithmetic of each of the two models. The layers of the original come from huggingface.co one after the other, twice.
set -e
L=$(cd $(dirname $0)/.. && pwd); . $L/place.sh; W=${W:-$ROOT/w/glimmer} M=${M:-meta-models/Muse-Glimmer-1.5-30B} SIZE=${SIZE:-8.7} ROWS=${ROWS:-256} SUMS=${SUMS-900}
mkdir -p $W; . $L/keep.sh; . $L/start.sh
begin test_glimmer.Compressor 'KL\|^far\|^OK'
back; cd $Z/large
[ -f $W/texts.npz ] || { step texts; python3 glimmer_texts.py $M $W/texts.npz; keep texts.npz; }
if python3 $L/begin.py $W/texts.npz 200000; then keep texts.npz; fi
[ -f $W/states/all.pt ] || rm -rf $W/states  # 28 GB of an earlier attempt
P="--data $W/texts.npz --statistics $W/statistics.pt --size $SIZE --rows $ROWS"
[ -f $W/statistics.pt ] || { step statistics; python3 glimmer.py statistics $M $P --work $W/states; keep statistics.pt; rm -rf $W/states; }
[ -f $W/better.pt ] || { step measure; python3 glimmer.py measure $M $P --out $W/better.tmp && mv $W/better.tmp $W/better.pt; keep better.pt; }
made; P=${P/statistics.pt/better.pt}
for stop in 9 18 27 36 45 0; do  # so another machine can go on from there
  [ ! -f $W/muse.zdram ] || break
  at=$(ls $W/layers 2> /dev/null | sed -n 's/^state-\([0-9]*\)-X.npy$/\1/p')
  if [ -f $W/layers/whole.pickle ] || [ $stop != 0 -a ${at:-0} -ge $stop ]; then continue; fi
  step "run until ${stop/#0/the end}"; python3 glimmer.py run $M $P --parts $W/layers --after 1 13 25 37 49 --every 9 --stop $stop; keep layers
done
[ -f $W/muse.zdram ] || { step join; python3 glimmer.py join $M --parts $W/layers --out $W/muse.tmp && mv $W/muse.tmp $W/muse.zdram; keep muse.zdram; }
[ -f $W/muse.scout ] || { step predictor; PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True python3 flash.py $W/muse.zdram $M-assistant $W/layers $W/scout.tmp $M && mv $W/scout.tmp $W/muse.scout; keep muse.scout; }
only
[ -f $W/right.txt ] || rm -f $W/muse.sieve $W/muse.i32  # an earlier one came from wrong states, see muse/probe.cpp
[ -f $W/exam.jsonl ] || { step "does it work?"; lscpu | grep -i "model name\|^flags" | sed 's/.*\(Model name.*\)/\1/' | tr ' ' '\n' | grep -i "xeon\|epyc\|amd\|intel\|cpu\|ghz\|avx\|vnni\|amx" | tr '\n' ' '; echo
  g++ -std=c++20 -O3 -march=x86-64-v3 -ffp-contract=off -I$Z/include -I$Z/src $L/muse/probe.cpp -L$B -lzerodram -Wl,-rpath,$B -o $B/probe
  for cpu in ""; do echo "wanted: ${cpu:-the best}"; ZERODRAM_CPU=$cpu; if [ -n "$cpu" ]; then export ZERODRAM_CPU; else unset ZERODRAM_CPU; fi; $B/probe $W/first-1.zdram 1 || true; done; unset ZERODRAM_CPU
  python3 $L/muse/why.py $W/muse.zdram $W/texts.npz; }
[ -f $W/exam.jsonl ] || { step exam; rm -f $W/exam.tmp; SHORT=1 bash $L/exam.sh $W/muse.zdram $W/exam.tmp && mv $W/exam.tmp $W/exam.jsonl; keep exam.jsonl; }  # one or two words per second with two cores: two hours
[ -z "$KEEP" ] || ! signed || { step "places of their own"; bash $L/own.sh || echo "that did not work"; }
[ -z "$SUMS" ] || { step sums; for m in $ROOT/w/five/mini $W/muse; do [ -f $(dirname $m)/sums.jsonl ] || [ ! -f $m.zdram ] || python3 $L/arithmetic.py $m.zdram $(dirname $m)/sums.jsonl $SUMS || echo "that did not work"; done; keep sums.jsonl; }
[ -n "$SIEVE" ] || { step "without a quick choice: the program makes it from the first words that the model writes"; exit 0; }
[ -f $W/muse.sieve ] || { step sieve; python3 $L/words.py $W/texts.npz $W/muse.i32; python3 sieve.py $W/muse.zdram $W/new.sieve $W/muse.i32 --states 20000 && mv $W/new.sieve $W/muse.sieve; echo 'made with right states' > $W/right.txt; keep muse.sieve right.txt; }
wait; step done; ls -l $W/muse.{zdram,scout,sieve}; sha256sum $W/muse.{zdram,scout,sieve}
