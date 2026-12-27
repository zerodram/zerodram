#!/bin/bash
# try.sh NAME=VALUE.. -- N..: reading times of the build of `next` with these settings
S=/private/tmp/claude-501/s/054643510231/scratchpad
pgrep -f "^/Applications/ZeroDRAM.app/Contents/MacOS" >/dev/null && { echo "the app is open: stop"; exit 1; }
set_=(); while [ "$1" != -- ]; do set_+=("$1"); shift; done; shift
cd $S/t/small
B=${BUILD:-$S/big/nextbuild}
env PYTHONPATH=$S/big/next/python ZERODRAM_LIBRARY=$B/libzerodram.dylib ZERODRAM_PROGRAM=$B/zerodram ZERODRAM_CACHE=$S/t/small/cache W=${W:-4} "${set_[@]}" /usr/bin/python3 ${SCRIPT:-laps.py} "$HOME/Library/Application Support/ZeroDRAM/models/qwen4-35b.zdram" 8.59e9 "$@" 2>&1 | grep -v "tokens in the text"
