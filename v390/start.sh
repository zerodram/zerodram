# start.sh: for the scripts all.sh, which read it. The sources, the library and a test of the whole way with a small model. A machine with two slow processors compiles for eight minutes, so this happens in the background while the graphics card works on
# the texts and the statistics, which need no library. W: the folder of the work, L: the folder of these scripts
Z=${Z:-$ROOT/z} B=${B:-$ROOT/b} BRANCH=${BRANCH:-mini} R=https://github.com/zerodram/zerodram
begin() {  # TEST FILTER
  step sources; mkdir -p $B; (flock 8; [ -d $Z ] && git -C $Z pull -q || git clone -q --depth 1 -b $BRANCH $R $Z) 8> $B/sources.lock
  export PYTHONPATH=$Z/python:$Z/tests ZERODRAM_LIBRARY=$B/libzerodram.so ZERODRAM_PROGRAM=$B/zerodram LARGE=$Z/large SMALL="$1" SHOWN="$2"
  python3 -c 'import safetensors, transformers' 2> /dev/null || pip install -q safetensors transformers
  [ -e /dev/nvidia0 ] || export NVCC=none  # a machine without a card
  command -v nvcc > /dev/null || [ ! -e /dev/nvidia0 ] || { step "no compiler for the card, so one is installed"; (apt-get update && apt-get install -y nvidia-cuda-toolkit) > $W/nvcc.log 2>&1 || tail -3 $W/nvcc.log; }
  nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2> /dev/null || echo "no graphics card"; free -g | sed -n 2p; df -h $ROOT | tail -1
  (set -e; exec 7> $B/build.lock; flock 7; v=$B/ready-$(git -C $Z rev-parse --short HEAD:src); [ -f $v ] || { cd $Z; nice ./build.sh $B > $W/build.log 2>&1; touch $v; step "the library is ready"; }; exec 7>&-
   t=$B/tested-$SMALL-$(git -C $Z rev-parse --short HEAD:large)  # every state of the programs once
   [ -f $t ] || { cd $Z/tests; nice python3 -W ignore -m unittest $SMALL > $W/test.log 2>&1; touch $t; step "the test has passed"; }) & made=$!
}
made() {  # waits for both. What went wrong is shown, and nothing goes on
  wait $made || { step "the library or the test has failed"; tail -5 $W/build.log; tail -40 $W/test.log; exit 1; }
  [ ! -f $W/test.log ] || grep -a "$SHOWN" $W/test.log | tail -12
}
