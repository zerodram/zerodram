#!/bin/zsh
# tally.sh NAME TOKENS ENV...   One run with exact experts on the partial V4: time per token, readers, forecasts
export S=/private/tmp/claude-501/s/054643510231/scratchpad; source $S/env.sh
export ZERODRAM_LIBRARY=$S/big/roughbuild2/libzerodram.dylib ZD_TALLY=1
name=$1 tokens=$2; shift 2
env "$@" $PY $S/t/v4/one.py $S/t/v4/models/v4.zdram ${MEMORY:-6500} $tokens $S/big/hy/docs/architecture.md 2>&1 | sed "s/^/$name: /"
