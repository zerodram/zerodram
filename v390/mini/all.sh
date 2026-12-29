#!/bin/bash
# MiniCPM5-15B-A2.5B on a free graphics card, from nothing to its three files. Every step is left out if its result is there.
#   (KEEP=NAME/work UNTIL=card bash /content/lab/v390/mini/all.sh > /content/w/mini.log 2>&1 &)
# On Kaggle: see place.sh. KEEP, UNTIL: see keep.sh. STEP: the harm that a rounding may do, less makes a larger file. ROWS: texts for the rounding. SEEN: texts for the statistics.
# FROM: a folder of an earlier file, whose texts and statistics are taken. The first file, `mini`, had 9.59 GB with STEP=3.2e-6.
set -e
L=$(cd $(dirname $0)/.. && pwd); . $L/place.sh; W=${W:-$ROOT/w/light} FROM=${FROM:-$ROOT/w/mini} M=${M:-openbmb/MiniCPM5-15B-A2.5B} STEP=${STEP:-2.4e-5} ROWS=${ROWS:-384} SEEN=${SEEN:-64} O=${O:-$ROOT/original}
mkdir -p $W $FROM; . $L/keep.sh; . $L/start.sh
begin test_minicpm.Compressor 'KL\|scores\|^OK'
for w in $FROM $W; do SKIP=$([ $w = $W ] || echo '*.zdram') W=$w back; done; cd $Z/large
for f in texts.npz statistics.pt; do [ -f $W/$f ] || [ ! -f $FROM/$f ] || ln $FROM/$f $W/$f; done
if [ ! -f $W/mini.zdram ] && [ ! -f $O/done ]; then
  step original; mkdir -p $O
  for f in $(python3 -c "import json, urllib.request as u; print(*(x['rfilename'] for x in json.load(u.urlopen('https://huggingface.co/api/models/$M'))['siblings'] if x['rfilename'].endswith(('.json', '.jinja', '.safetensors'))))"); do
    [ -f $O/$f ] || { curl -sfL --retry 9 -o $O/$f.part https://huggingface.co/$M/resolve/main/$f && mv $O/$f.part $O/$f; }
  done; touch $O/done
fi
[ -f $W/texts.npz ] || { step texts; python3 -W ignore minicpm_texts.py $O $W/texts.npz; keep texts.npz; }
if [ -f $FROM/last.pt ] && [ ! -f $FROM/losses.txt ]; then step losses; python3 $L/mini/losses.py $O $FROM/last.pt agent italian > $FROM/losses.txt; cat $FROM/losses.txt; fi
if python3 $L/begin.py $W/texts.npz 0; then keep texts.npz; fi
P="--data $W/texts.npz --statistics $W/statistics.pt"
[ -f $W/statistics.pt ] || { step statistics; python3 minicpm.py statistics $O $P --rows $SEEN --fast; keep statistics.pt; }
made
[ -f $W/mini.zdram ] || [ -f $W/parts/whole.pickle ] || { step run; python3 minicpm.py run $O $P --rows $ROWS --step $STEP --parts $W/parts --keep $W/last.pt --tests 8 --fast; }
[ -f $W/mini.zdram ] || { step join; python3 minicpm.py join $O --parts $W/parts --out $W/mini.tmp && mv $W/mini.tmp $W/mini.zdram; keep mini.zdram; }
[ -f $W/mini.scout ] || { step predictor; python3 spark.py $W/mini.zdram $M-DSpark $W/statistics.pt $W/texts.npz $W/scout.tmp $M && mv $W/scout.tmp $W/mini.scout; keep mini.scout; }
only
[ -f $W/mini.sieve ] || { step sieve; mkdir -p $W/tok; for f in tokenizer.json tokenizer_config.json chat_template.jinja; do curl -sfL -o $W/tok/$f https://huggingface.co/$M/resolve/main/$f; done; python3 $L/words.py $W/texts.npz $W/mini.i32 $W/tok/tokenizer.json; python3 sieve.py $W/mini.zdram $W/sieve.tmp $W/mini.i32 && mv $W/sieve.tmp $W/mini.sieve; keep mini.sieve; }
[ -f $W/exam.jsonl ] || { step exam; bash $L/exam.sh $W/mini.zdram $W/exam.tmp && mv $W/exam.tmp $W/exam.jsonl; keep exam.jsonl; }
wait; step done; ls -l $W/mini.{zdram,scout,sieve}; sha256sum $W/mini.{zdram,scout,sieve}
