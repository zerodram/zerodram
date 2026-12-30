#!/bin/bash
# one.sh NAME THREADS STEPS [COMMAND BEFORE ...]: passes per second and the power of the whole computer while they are computed
S=${S:?the folder of the scratch files}; cd $S/t/slow; M="$HOME/Library/Application Support/ZeroDRAM/models/${MODEL:-qwen4-35b}.zdram"; export ZERODRAM_CACHE=$S/t/small/cache
$S/t/watt/smc2 60 .5 > w.$1 & q=$!
AGAIN=1 "${@:4}" ./joule "$M" $2 ${FLAGS:-64} ${MEM:-8590} $S/t/joule/mix.i32 150 $3 $1 > o.$1 2> e.$1; kill $q 2> /dev/null; wait $q 2> /dev/null
tail -1 o.$1 | cut -c1-230
python3 - $1 <<'P'
import sys
n=sys.argv[1]; a,b,k=open('e.'+n).read().split()[-3:]; a,b,k=float(a),float(b),int(k)
w=[float(x.split()[1]) for x in open('w.'+n) if x[0].isdigit() and a+3<=float(x.split()[0])<=b+.5]
p=sum(w)/len(w) if w else 0; print(f'   {n}: {k/(b-a):.1f} passes/s, whole computer {p:.2f} W from {len(w)} looks, {(p-.95)/(k/(b-a)):.3f} J a pass without the rest')
P
