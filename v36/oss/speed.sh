source $S/ossenv.sh
while pgrep -f "oss/check3.py" > /dev/null; do sleep 2; done
shasum -a 256 $S/t/oss/gpt-oss-20b.zdram | cut -c1-64 > $S/t/oss/sha.txt
sleep 20
(while [ ! -f $S/t/oss/stop ]; do echo "$(date +%H:%M:%S) $($S/temp)"; sleep 4; done) > $S/t/oss/temps.log & 
cd $S/big/oss/bench; M=$S/t/oss/gpt-oss-20b.zdram
$PY open.py $S/t/oss/open.jsonl "8 GB=$M,8000,,--power,full" "6 GB=$M,6000,,--power,full" "4 GB=$M,4000,,--power,full" "3 GB=$M,3000,,--power,full" "2 GB=$M,2000,,--power,full" "8 GB auto=$M,8000,,--power,auto" --pause 8 > $S/t/oss/open.log 2>&1
touch $S/t/oss/stop; wait; rm $S/t/oss/stop
cut -c1-420 $S/t/oss/open.log; sort -k2 -n -r $S/t/oss/temps.log | head -2; $S/temp; date
