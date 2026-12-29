#!/bin/bash
# kaggle.sh NAME/work: both new models on a machine of Kaggle with two cards, up to 12 hours. NAME/work: a place on huggingface.co that nobody else sees. The machine asks for access to it with a short code, which has to be entered on huggingface.co
# within five minutes; then it asks for the next one, six times. Without that it stops, as nothing would remain of its work. What it has kept there it goes on with, if it is started again. If one of the two fails, the other one goes on, and
# the first begins again as soon as there is something new in the branches lab or mini.
#   rm -rf /tmp/zd/lab; git clone -q --depth 1 -b lab https://github.com/zerodram/zerodram /tmp/zd/lab && bash /tmp/zd/lab/v390/kaggle.sh NAME/work
export KEEP=$1 UNTIL=${UNTIL-card} HF_HUB_DISABLE_PROGRESS_BARS=1 PYTHONUNBUFFERED=1 PYTHONWARNINGS=ignore
L=$(cd $(dirname $0) && pwd); . $L/place.sh; mkdir -p $ROOT/w
pkill -f "$L/[a-z]*/all.sh"; pkill -f "large/|glimmer.py|minicpm.py"  # what is left of an earlier start
echo "$(nproc) processors"; free -g | sed -n 2p; df -h /tmp /kaggle/working | cat; nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
command -v hf > /dev/null || pip install -q -U huggingface_hub
for k in 1 2 3 4 5 6; do hf auth whoami > /dev/null 2>&1 && break; timeout 290 hf auth login < /dev/null; done
hf auth whoami > /dev/null 2>&1 || { echo "nobody has let this machine in"; exit 1; }
say() { sed -u "s/^/$1 | /"; }
news() { git -C $L ls-remote origin refs/heads/lab refs/heads/mini | cut -f1 | tr '\n' ' '; }
run() {  # NAME CARD
  local was k; for k in 1 2 3 4 5 6 7 8 9; do
    was=$(news); CUDA_VISIBLE_DEVICES=$2 bash $L/$1/all.sh 2>&1 && return
    echo "== $(date +%H:%M:%S) failed. It begins again when there is something new"
    while [ "$(news)" = "$was" ]; do sleep 60; done; (flock 8; git -C $L pull -q) 8> $ROOT/lab.lock
  done
}
run muse 0 | say muse & run mini 1 | say mini &
while sleep 600; do echo "== $(date +%H:%M:%S) $(free -g | awk 'NR == 2 {print $3 " of " $2 " GB in use"}'), $(df -h $ROOT | awk 'NR == 2 {print $4 " of the disk free"}'), cards: $(nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader | tr '\n' ' ')"; done & w=$!
wait %1 %2; kill $w; hf auth logout > /dev/null 2>&1; ls -l $ROOT/w/*/*.zdram $ROOT/w/*/*.scout
