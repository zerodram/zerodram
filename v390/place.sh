# place.sh: for the scripts all.sh, which read it first: the folder of everything, ROOT. Colab: /content. Kaggle: /tmp/zd, as /kaggle/working has only 20 GB. What is there is gone with the machine, so KEEP should be set (keep.sh).
# A machine with two cards does two models at once, each with its own card. Sources and library are made once, and the second one waits for them:
#   mkdir -p /tmp/zd/w; export KEEP=NAME/work UNTIL=card; CUDA_VISIBLE_DEVICES=0 bash lab/v390/muse/all.sh > /tmp/zd/w/muse.log 2>&1 & CUDA_VISIBLE_DEVICES=1 bash lab/v390/mini/all.sh > /tmp/zd/w/mini.log 2>&1 & wait
[ -n "$ROOT" ] || if [ -d /kaggle/working ]; then ROOT=/tmp/zd; else ROOT=/content; fi
mkdir -p $ROOT; [ ! -d /usr/local/cuda/bin ] || PATH=$PATH:/usr/local/cuda/bin
