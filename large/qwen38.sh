#!/bin/bash
# qwen38.sh KEEP COMMIT: Qwen3.8-27B on a machine of Kaggle with a graphics card, from nothing to its file, in one go. It is the same script from the
# beginning to the end: the sources are those of COMMIT, and the machine never takes newer ones by itself.
#   KEEP: a place on huggingface.co that nobody else sees, like NAME/work. The machine asks for access to it with a short code within five minutes,
#   six times; without it nothing would remain of the work, and it stops. What it has kept there it goes on with, if it is started again.
#   git clone -q -b dense https://github.com/zerodram/zerodram /tmp/zd/z && git -C /tmp/zd/z checkout -q COMMIT && bash /tmp/zd/z/large/qwen38.sh NAME/work COMMIT
# Only the weights are rounded and fitted, with least squares (see qwen38.py): nothing is trained. The original is read from huggingface.co layer by
# layer and not kept. SIZE: GB of the file. ROWS: texts for the fits.
set -e
KEEP=$1 COMMIT=$2 ROOT=/tmp/zd M=${M:-Qwen/Qwen3.8-27B} SIZE=${SIZE:-9.6} ROWS=${ROWS:-192}
Z=$ROOT/z B=$ROOT/b W=$ROOT/w/q38
[ -n "$KEEP" ] && [ -n "$COMMIT" ] || { echo "usage: qwen38.sh NAME/work COMMIT"; exit 1; }
[ "$(git -C $Z rev-parse HEAD)" = "$(git -C $Z rev-parse "$COMMIT^{commit}")" ] || { echo "the sources are not those of $COMMIT"; exit 1; }
export HF_HUB_DISABLE_PROGRESS_BARS=1 PYTHONUNBUFFERED=1 PYTHONWARNINGS=ignore PYTHONPATH=$Z/python:$Z/tests
export ZERODRAM_LIBRARY=$B/libzerodram.so ZERODRAM_PROGRAM=$B/zerodram CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES-0}
mkdir -p $W $B
step() { echo "== $(date +%H:%M:%S) $*"; }
step "machine, sources $(git -C $Z rev-parse --short HEAD)"; echo "$(nproc) processors"; free -g | sed -n 2p; df -h $ROOT | tail -1
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2> /dev/null || { echo "no graphics card: this needs one"; exit 1; }
command -v hf > /dev/null || pip install -q -U huggingface_hub
python3 -c 'import transformers.models.qwen3_5' 2> /dev/null || pip install -q -U safetensors transformers
for k in 1 2 3 4 5 6; do hf auth whoami > /dev/null 2>&1 && break; timeout 290 hf auth login < /dev/null || true; done
hf auth whoami > /dev/null 2>&1 || { echo "nobody has let this machine in"; exit 1; }

keep() {  # files and folders of W as they are now, in KEEP
  local f s x b; for f in "$@"; do
    s=$(mktemp -d $W/keep.XXXX); b=$(date +%s)
    if [ -d $W/$f ]; then
      # A folder in steps, because a large upload is made of several commits and what is kept must never be a state whose files are missing: all but
      # the state; the arrays of the state; state.pt alone, in one commit, which makes it the state to go on from; and then the older arrays go.
      mkdir -p $s/a $s/b
      for x in $W/$f/*; do [ -e $x ] || continue; case ${x##*/} in *.tmp) ;; state*|whole.pickle) cp -rl $x $s/b/ ;; *) cp -rl $x $s/a/ ;; esac; done
      for k in 1 2 3 4; do
        if hf upload $KEEP $s/a q38/$f --private > $W/keep.log 2>&1 && { [ -z "$(ls $s/b)" ] || {
             hf upload $KEEP $s/b q38/$f --private --exclude state.pt >> $W/keep.log 2>&1 &&
             { [ ! -f $s/b/state.pt ] || hf upload $KEEP $s/b/state.pt q38/$f/state.pt --private >> $W/keep.log 2>&1; }; }; }; then
          [ -z "$(ls $s/b)" ] || hf upload $KEEP $s/b q38/$f --private --delete 'state-*' >> $W/keep.log 2>&1 || echo "the older states of $f stay there for now"
          step "kept: $f, $(($(date +%s) - b)) s"; break
        fi
        echo "could not keep $f"; tail -3 $W/keep.log; sleep 60
      done
    else
      cp -l $W/$f $s/
      for k in 1 2 3 4; do
        if hf upload $KEEP $s/$f q38/$f --private > $W/keep.log 2>&1; then step "kept: $f, $(($(date +%s) - b)) s"; break; fi
        echo "could not keep $f"; tail -3 $W/keep.log; sleep 60
      done
    fi
    rm -rf $s
  done
}
step "what is kept"  # only a place that does not exist means nothing; any other trouble stops here, or the work kept would be done again and lost
if python3 -c 'import sys, huggingface_hub as h; sys.exit(0 if h.HfApi().repo_exists(sys.argv[1]) else 3)' $KEEP; then
  rm -rf $ROOT/k; hf download $KEEP --include "q38/*" --local-dir $ROOT/k > /dev/null; [ ! -d $ROOT/k/q38 ] || cp -rl $ROOT/k/q38/. $W/
elif [ $? = 3 ]; then echo "nothing is kept yet"; else echo "cannot see what is kept"; exit 1; fi
ls $W

step "library and test"  # the engine runs on the processors here; the tests show that compressor and engine agree on a small model
(cd $Z && NVCC=none ./build.sh $B > $W/build.log 2>&1) || { tail -20 $W/build.log; exit 1; }
(cd $Z/tests && CUDA_VISIBLE_DEVICES= python3 -W ignore -m unittest test_dense test_qwen38 > $W/test.log 2>&1) || { tail -40 $W/test.log; exit 1; }
grep -a "^KL\|bytes,\|^OK\|^Ran" $W/test.log
step "vocabulary"  # what join does with the files of the tokenizer at the end, now: a fault shows here, not after hours (and it does not stop the work)
python3 - $M $W/tokenizer << 'EOF' || echo "join cannot write this vocabulary: the file will need a newer commit, which goes on from what is kept"
import os, sys, huggingface_hub as h
from zerodram.text import from_json
for name in 'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja':
    h.hf_hub_download(sys.argv[1], name, local_dir=sys.argv[2])
print(len(from_json(os.path.join(sys.argv[2], 'tokenizer.json'), values=dict(reasoning_effort='medium'))), 'bytes of vocabulary, as join will write them')
EOF

cd $Z/large
P="--data $W/texts.npz --size $SIZE"
[ -f $W/texts.npz ] || { step texts; python3 qwen38_texts.py $M $W/texts.tmp.npz && mv $W/texts.tmp.npz $W/texts.npz; keep texts.npz; }
[ -f $W/statistics.pt ] || { step statistics; python3 qwen38.py statistics $M $P --statistics $W/statistics.pt --work $W/states; rm -rf $W/states; keep statistics.pt; }
[ -f $W/better.pt ] || { step measure; python3 qwen38.py measure $M $P --statistics $W/statistics.pt --out $W/better.tmp && mv $W/better.tmp $W/better.pt; keep better.pt; }
for stop in 16 32 48 0; do  # so another machine can go on from there
  [ ! -f $W/q38.zdram ] || break
  at=$(ls $W/parts 2> /dev/null | sed -n 's/^state-\([0-9]*\)-X.npy$/\1/p' | sort -n | tail -1)
  if [ -f $W/parts/whole.pickle ] || [ $stop != 0 -a ${at:-0} -ge $stop ]; then continue; fi
  step "run until ${stop/#0/the end}"; python3 qwen38.py run $M $P --statistics $W/better.pt --parts $W/parts --rows $ROWS --every 8 --stop $stop; keep parts
done
[ -f $W/q38.zdram ] || { step join; python3 qwen38.py join $M --parts $W/parts --out $W/q38.tmp && mv $W/q38.tmp $W/q38.zdram; keep q38.zdram; }
$ZERODRAM_PROGRAM info $W/q38.zdram | head -12
step done; ls -l $W/q38.zdram; sha256sum $W/q38.zdram
