#!/bin/bash
# companions.sh MODEL.zdram FOLDER: the predictor and the sieve for another file of gpt-oss with the same tables (nothing is calculated anew but the first 16 words)
export S=${S:?}; . $S/t/mega/env.sh; export ZERODRAM_LIBRARY=${ENGINE:-$S/t/gap/k1}/libzerodram.dylib PYTHONWARNINGS=ignore PYTHONPATH=$S/big/joint/python; name=$(basename "$1" .zdram); mkdir -p "$2"
MODEL="$1" taskpolicy -b nice /usr/bin/python3 $S/t/flare/pack2.py $S/t/flare/carry4.npz "$2/$name.scout" && taskpolicy -b nice /usr/bin/python3 $S/t/sieve/make.py oss "$1" "$2/$name.sieve"; ls -la "$2"
