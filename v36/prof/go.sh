# go.sh N [way]: builds a copy of the neural tree with timers and reads N tokens
export S=/private/tmp/claude-501/s/054643510231/scratchpad; . $S/env.sh
rsync -a --delete --exclude .git $S/big/neural/ $S/t/prof/rt/; cd $S/t/prof; /usr/bin/python3 laps6.py rt || exit 1; cd rt
NVCC=none taskpolicy -c utility ./build.sh $S/t/prof/rtbuild 2>&1 | grep -E "error" -A5 | head -20
export PYTHONPATH=$S/big/neural/python ZERODRAM_LIBRARY=$S/t/prof/rtbuild/libzerodram.dylib; $PY $S/t/prof/read.py $1 neural 2>&1 | grep "LAP\|tokens"
