#!/bin/bash
# kaggle.sh NAME/work: both new models on a machine of Kaggle with two cards, in a run that nobody watches ("Save & Run All", up to 12 hours). NAME/work: a place on huggingface.co that nobody else sees. The machine asks for access to it with a short
# code, which has to be entered on huggingface.co within a quarter of an hour. Without that it stops at once, as nothing would remain of its work. What it has kept there it goes on with, if it is started again.
#   rm -rf /tmp/zd/lab; git clone -q --depth 1 -b lab https://github.com/zerodram/zerodram /tmp/zd/lab && bash /tmp/zd/lab/v390/kaggle.sh NAME/work
export KEEP=$1 UNTIL=${UNTIL-card} HF_HUB_DISABLE_PROGRESS_BARS=1 PYTHONUNBUFFERED=1 PYTHONWARNINGS=ignore
L=$(cd $(dirname $0) && pwd); . $L/place.sh; mkdir -p $ROOT/w
echo "$(nproc) processors"; free -g | sed -n 2p; df -h /tmp /kaggle/working | cat; nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
command -v hf > /dev/null || pip install -q -U huggingface_hub
hf auth whoami > /dev/null 2>&1 || timeout 900 hf auth login < /dev/null || { echo "nobody has let this machine in"; exit 1; }
hf auth whoami > /dev/null 2>&1 || { echo "not signed in"; exit 1; }
say() { sed -u "s/^/$1 | /"; }
CUDA_VISIBLE_DEVICES=0 bash $L/muse/all.sh 2>&1 | say muse & CUDA_VISIBLE_DEVICES=1 bash $L/mini/all.sh 2>&1 | say mini &
while sleep 600; do echo "== $(date +%H:%M:%S) $(free -g | awk 'NR == 2 {print $3 " of " $2 " GB in use"}'), $(df -h $ROOT | awk 'NR == 2 {print $4 " of the disk free"}'), cards: $(nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader | tr '\n' ' ')"; done & w=$!
wait %1 %2; kill $w; hf auth logout > /dev/null 2>&1; ls -l $ROOT/w/*/*.zdram $ROOT/w/*/*.scout
