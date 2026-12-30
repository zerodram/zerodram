#!/bin/bash
# power.sh "MODE THREADS" ...: speed, and the power of the whole computer in the last 8 of 14 seconds
S=${S:?a folder for the experiments}
for a in "$@"; do
    $S/t/watt/smc2 14.5 1 > p.txt & q=$!
    ./row ${a%% *} $(echo $a | cut -d' ' -f2) 14 1.2 $(echo $a | cut -d' ' -f3) > r.txt
    wait $q
    head -14 p.txt | tail -8 | awk -v r="$(cat r.txt)" '{s+=$2;n++} END{split(r,f," "); w=s/n; print r; printf("      whole computer %.2f W, %.3f J a pass without the .97 W of rest\n", w, (w-.97)/f[4])}'
    $S/temp | head -1
    sleep 4
done
