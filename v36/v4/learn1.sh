export S=/private/tmp/claude-501/s/054643510231/scratchpad; source $S/env.sh
export ZERODRAM_LIBRARY=$S/big/roughbuild3/libzerodram.dylib
export ZD_DUMP=$($PY $S/t/v4/pick.py $S/t/v4/models/v4.zdram.part 4,12,20,28,36,41 2,10 2>/dev/null) ZD_DUMP_TO=$S/t/v4/dump
cd $S/big/hy
exec $PY $S/t/v4/learn.py $S/t/v4/models/v4.zdram 6500 $S/t/v4/ghosts.f32 2048 README.it.md docs/results.md src/server.cpp docs/large.md docs/server.md
