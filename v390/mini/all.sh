#!/bin/bash
# MiniCPM5-15B-A2.5B on a free graphics card, from nothing to its three files. Every step is left out if its result is there.
#   (KEEP=NAME/work UNTIL=card bash /content/lab/v390/mini/all.sh > /content/w/mini.log 2>&1 &)
# KEEP, UNTIL: see keep.sh. STEP: the harm that a rounding may do, less makes a larger file. ROWS: texts for the rounding. SEEN: texts for the statistics.
set -e
W=${W:-/content/w/mini} Z=/content/zm B=/content/bm M=${M:-openbmb/MiniCPM5-15B-A2.5B} STEP=${STEP:-3.2e-6} ROWS=${ROWS:-256} SEEN=${SEEN:-64} R=https://github.com/zerodram/zerodram O=/content/original L=$(cd $(dirname $0)/.. && pwd)
mkdir -p $W; . $L/keep.sh
step sources; [ -d $Z ] && git -C $Z pull -q || git clone -q --depth 1 -b mini $R $Z
[ -f $B/libzerodram.so ] || (cd $Z && ./build.sh $B > $W/build.log 2>&1)
export PYTHONPATH=$Z/python:$Z/tests ZERODRAM_LIBRARY=$B/libzerodram.so ZERODRAM_PROGRAM=$B/zerodram LARGE=$Z/large
python3 -c 'import safetensors, transformers' 2> /dev/null || pip install -q safetensors transformers
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true; free -g | sed -n 2p; df -h /content | tail -1
if [ ! -f $B/tested ]; then step test; (cd $Z/tests && python3 -W ignore -m unittest test_minicpm.Compressor > $W/test.log 2>&1) || { tail -30 $W/test.log; exit 1; }; grep -a "KL\|scores\|OK" $W/test.log | tail -4; touch $B/tested; fi
back; cd $Z/large
if [ ! -f $W/mini.zdram ] && [ ! -f $O/done ]; then
  step original; mkdir -p $O
  for f in $(python3 -c "import json, urllib.request as u; print(*(x['rfilename'] for x in json.load(u.urlopen('https://huggingface.co/api/models/$M'))['siblings'] if x['rfilename'].endswith(('.json', '.jinja', '.safetensors'))))"); do
    [ -f $O/$f ] || { curl -sfL --retry 9 -o $O/$f.part https://huggingface.co/$M/resolve/main/$f && mv $O/$f.part $O/$f; }
  done; touch $O/done
fi
[ -f $W/texts.npz ] || { step texts; python3 -W ignore minicpm_texts.py $O $W/texts.npz; keep texts.npz; }
P="--data $W/texts.npz --statistics $W/statistics.pt"
[ -f $W/statistics.pt ] || { step statistics; python3 minicpm.py statistics $O $P --rows $SEEN --fast; keep statistics.pt; }
[ -f $W/mini.zdram ] || [ -f $W/parts/whole.pickle ] || { step run; python3 minicpm.py run $O $P --rows $ROWS --step $STEP --parts $W/parts --keep $W/last.pt --tests 8 --fast; }
[ -f $W/mini.zdram ] || { step join; python3 minicpm.py join $O --parts $W/parts --out $W/mini.tmp && mv $W/mini.tmp $W/mini.zdram; keep mini.zdram; }
[ -f $W/mini.scout ] || { step predictor; python3 spark.py $W/mini.zdram $M-DSpark $W/statistics.pt $W/texts.npz $W/scout.tmp $M && mv $W/scout.tmp $W/mini.scout; keep mini.scout; }
only
[ -f $W/mini.sieve ] || { step sieve; mkdir -p $W/tok; for f in tokenizer.json tokenizer_config.json chat_template.jinja; do curl -sfL -o $W/tok/$f https://huggingface.co/$M/resolve/main/$f; done; python3 $L/words.py $W/texts.npz $W/mini.i32 $W/tok/tokenizer.json; python3 sieve.py $W/mini.zdram $W/sieve.tmp $W/mini.i32 && mv $W/sieve.tmp $W/mini.sieve; keep mini.sieve; }
[ -f $W/exam.jsonl ] || { step exam; bash $L/exam.sh $W/mini.zdram $W/exam.tmp && mv $W/exam.tmp $W/exam.jsonl; keep exam.jsonl; }
wait; step done; ls -l $W/mini.{zdram,scout,sieve}; sha256sum $W/mini.{zdram,scout,sieve}
