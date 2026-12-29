#!/bin/bash
# MiniCPM5-15B-A2.5B on a free graphics card, from nothing to its three files. Every step is left out if its result is there.
#   (bash /content/lab/v390/mini/all.sh > /content/w/mini.log 2>&1 &)
# STEP: the harm that a rounding may do, less makes a larger file. ROWS: texts for the rounding. SEEN: texts for the statistics.
set -e
W=${W:-/content/w} Z=/content/zm B=/content/bm M=${M:-openbmb/MiniCPM5-15B-A2.5B} STEP=${STEP:-3.2e-6} ROWS=${ROWS:-256} SEEN=${SEEN:-64} R=https://github.com/zerodram/zerodram O=/content/original
mkdir -p $W; step() { echo "== $(date +%H:%M:%S) $*"; }
step sources; [ -d $Z ] && git -C $Z pull -q || git clone -q --depth 1 -b mini $R $Z
[ -f $B/libzerodram.so ] || (cd $Z && ./build.sh $B > $W/build.log 2>&1)
export PYTHONPATH=$Z/python:$Z/tests ZERODRAM_LIBRARY=$B/libzerodram.so ZERODRAM_PROGRAM=$B/zerodram LARGE=$Z/large
python3 -c 'import safetensors, transformers' 2> /dev/null || pip install -q safetensors transformers
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; free -g | sed -n 2p; df -h /content | tail -1
if [ ! -f $W/mini-tested ]; then step test; (cd $Z/tests && python3 -W ignore -m unittest test_minicpm.Compressor > $W/mini-test.log 2>&1) || { tail -30 $W/mini-test.log; exit 1; }; grep -a "KL\|OK" $W/mini-test.log | tail -3; touch $W/mini-tested; fi
cd $Z/large
if [ ! -f $O/done ]; then
  step original; mkdir -p $O
  for f in $(python3 -c "import json, urllib.request as u; print(*(x['rfilename'] for x in json.load(u.urlopen('https://huggingface.co/api/models/$M'))['siblings'] if x['rfilename'].endswith(('.json', '.jinja', '.safetensors'))))"); do
    [ -f $O/$f ] || { curl -sfL --retry 9 -o $O/$f.part https://huggingface.co/$M/resolve/main/$f && mv $O/$f.part $O/$f; }
  done; touch $O/done
fi
[ -f $W/mini-texts.npz ] || { step texts; python3 -W ignore minicpm_texts.py $O $W/mini-texts.npz; }
P="--data $W/mini-texts.npz --statistics $W/mini.pt"
[ -f $W/mini.pt ] || { step statistics; python3 minicpm.py statistics $O $P --rows $SEEN --fast; }
[ -f $W/mini-run ] || { step run; python3 minicpm.py run $O $P --rows $ROWS --step $STEP --parts $W/mini-parts --keep $W/mini-keep.pt --tests 8 --fast; touch $W/mini-run; }
[ -f $W/mini.zdram ] || { step join; python3 minicpm.py join $O --parts $W/mini-parts --out $W/mini.tmp && mv $W/mini.tmp $W/mini.zdram; }
[ -f $W/mini.scout ] || { step predictor; python3 spark.py $W/mini.zdram $M-DSpark $W/mini.pt $W/mini-texts.npz $W/scout.tmp $M && mv $W/scout.tmp $W/mini.scout; }
[ -f $W/mini.sieve ] || { step sieve; python3 $(dirname $0)/../words.py $W/mini-texts.npz $W/mini.i32 $O/tokenizer.json; python3 sieve.py $W/mini.zdram $W/mini.sieve $W/mini.i32; }
[ -f $W/mini-exam.jsonl ] || { step exam; bash $(dirname $0)/../exam.sh $W/mini.zdram $W/mini-exam.jsonl; }
step done; ls -l $W/mini.{zdram,scout,sieve}; sha256sum $W/mini.{zdram,scout,sieve}
