S=/private/tmp/claude-501/s/054643510231/scratchpad; . $S/t/mega/env.sh
export ZERODRAM_CACHE=$S/t/small/cache-curve ZERODRAM_FOLDER=$S/t/pair/models ZERODRAM_PROGRAM=$S/t/mega/bm3/zerodram ZERODRAM_LIBRARY=$S/t/mega/bm3/libzerodram.dylib
rm -rf $S/t/small/cache-curve; mkdir -p $S/t/small/cache-curve; rm -f $S/t/mega/million524.jsonl
(sleep 3; bash $S/t/guard.sh million.py) > /dev/null 2>&1 &
cd $S/big/mega/bench
/usr/bin/python3 million.py $S/t/mega/million524.jsonl $S/t/pair/models/qwen4-35b.zdram $S/t/mega/perl524288.txt "What are the main areas of Perl that this text explains? Write one paragraph for each of them." \
  "Which manual page does the text begin with, and what is it about?" "Now tell me in your own words what a hash is in Perl, with a short example." --every 32768 --heat $S/temp --options=--power,auto,--readings,14000 > $S/t/mega/million524.out 2>&1
