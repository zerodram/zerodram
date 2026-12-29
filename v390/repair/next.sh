#!/bin/zsh
# After speed2.sh: how long passes of the shape of MiniCPM5 take, then the speeds of two variants of gpt-oss, always one after the other
export S=/private/tmp/claude-501/s/054643510231/scratchpad
while pgrep -f "v2/speed2.sh" > /dev/null; do sleep 2; done
cool() { for i in {1..30}; do [ ${$($S/temp)[1]%.*} -lt 42 ] && break; sleep 5; done; }
cd $S/big/mini || exit 1
cool; echo "== MiniCPM5's shape $(date +%T) $($S/temp)"
ZERODRAM_LIBRARY=$S/t/mini/b1/libzerodram.dylib /usr/bin/python3 -W ignore $S/t/mini/speed/pass.py $S/t/mini/speed/seven.zdram 7; $S/temp
zsh $S/t/v2/speed2.sh $S/t/v2/v-15.zdram $S/t/v2/v-05.zdram $S/t/v2/v-15.zdram $S/t/v2/v-05.zdram
