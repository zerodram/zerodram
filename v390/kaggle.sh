#!/bin/bash
# kaggle.sh NAME/work: both new models on a machine of Kaggle with two cards, up to 12 hours. NAME/work: a place on huggingface.co that nobody else sees. The machine asks for access to it with a short code, which has to be entered on huggingface.co
# within five minutes; then it asks for the next one, six times. Without that it stops, as nothing would remain of its work. What it has kept there it goes on with, if it is started again. The two do not wait for each other, and they can be led from
# afar: when the file again/muse or again/mini of the branch lab has changed, that part is stopped and begins again with the newest sources. A part that has failed waits for that, too.
# UNTIL= before it: also the steps that need no card, the quick choice of words and the exam. They go on a machine without a card, too, which costs nothing of the hours with one.
#   rm -rf /tmp/zd/lab; git clone -q --depth 1 -b lab https://github.com/zerodram/zerodram /tmp/zd/lab && bash /tmp/zd/lab/v390/kaggle.sh NAME/work
export KEEP=$1 UNTIL=${UNTIL-card} HF_HUB_DISABLE_PROGRESS_BARS=1 PYTHONUNBUFFERED=1 PYTHONWARNINGS=ignore
L=$(cd $(dirname $0) && pwd); . $L/place.sh; mkdir -p $ROOT/w
pkill -f "$L/[a-z]*/all.sh"; pkill -f "large/|glimmer.py|minicpm.py"  # what is left of an earlier start
echo "$(nproc) processors"; free -g | sed -n 2p; df -h /tmp /kaggle/working | cat; nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2> /dev/null
command -v hf > /dev/null || pip install -q -U huggingface_hub
for k in 1 2 3 4 5 6; do hf auth whoami > /dev/null 2>&1 && break; timeout 290 hf auth login < /dev/null; done
hf auth whoami > /dev/null 2>&1 || { echo "nobody has let this machine in"; exit 1; }
say() { sed -u "s/^/$1 | /"; }
wish() { (flock 8; git -C $L fetch -q --depth 1 origin lab && git -C $L show FETCH_HEAD:v390/again/$1) 8> $ROOT/lab.lock; }
run() {  # NAME CARD
  local was now p; for k in {1..60}; do
    now=$(wish $1); was=$now; (flock 8; git -C $L fetch -q --depth 1 origin lab && git -C $L reset -q --hard FETCH_HEAD) 8> $ROOT/lab.lock
    CUDA_VISIBLE_DEVICES=$2 setsid bash $L/$1/all.sh 2>&1 & p=$!
    while [ "$now" = "$was" ] && kill -0 $p 2> /dev/null; do sleep 45; now=$(wish $1 || echo "$was"); done
    if kill -0 $p 2> /dev/null; then kill -- -$p; sleep 5; kill -9 -- -$p 2> /dev/null; echo "== $(date +%H:%M:%S) begins again: $now"; continue; fi
    wait $p && return; echo "== $(date +%H:%M:%S) failed, and waits for a change of again/$1"
    while [ "$now" = "$was" ]; do sleep 45; now=$(wish $1 || echo "$was"); done; echo "== $(date +%H:%M:%S) begins again: $now"
  done
}
if [ -e /dev/nvidia0 ]; then { run muse 0 | say muse; } & all=$!; { run mini 1 | say mini; } & all="$all $!"
else { run mini 1 | say mini; run muse 0 | say muse; } & all=$!; fi  # the processors are enough for one at a time
while sleep 600; do echo "== $(date +%H:%M:%S) $(free -g | awk 'NR == 2 {print $3 " of " $2 " GB in use"}'), $(df -h $ROOT | awk 'NR == 2 {print $4 " of the disk free"}'), cards: $(nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader 2> /dev/null | tr '\n' ' ')"; done & w=$!
wait $all; kill $w; hf auth logout > /dev/null 2>&1; ls -l $ROOT/w/*/*.zdram $ROOT/w/*/*.scout
