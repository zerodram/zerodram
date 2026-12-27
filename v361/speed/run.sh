#!/bin/bash
# run.sh OUT CONFIG…: bench/open.py of next with scoutbuild
S=/private/tmp/claude-501/s/054643510231/scratchpad; cd $S/big/next/bench
export PYTHONPATH=$S/big/next/python ZERODRAM_LIBRARY=$S/big/scoutbuild/libzerodram.dylib ZERODRAM_PROGRAM=$S/big/scoutbuild/zerodram ZERODRAM_CACHE=$S/t/small/cache
o=$1; shift
exec /usr/bin/python3 open.py $S/t/speed361/$o "$@" --pause 4
