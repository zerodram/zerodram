source $S/ossenv.sh
rm -f $S/t/oss/stop
(while [ ! -f $S/t/oss/stop ]; do echo "$(date +%H:%M:%S) $($S/temp)"; sleep 4; done) > $S/t/oss/temps2.log & 
cd $S/big/oss/bench; M=$S/t/oss/gpt-oss-20b.zdram
$PY open.py $S/t/oss/open2.jsonl "8 GB=$M,8000,,--power,full" "6 GB=$M,6000,,--power,full" "8 GB auto=$M,8000,,--power,auto" "4 GB=$M,4000,,--power,full" --pause 8 > $S/t/oss/open2.log 2>&1
$PY open.py $S/t/oss/open2.jsonl "2 GB=$M,2000,,--power,full" --pause 4 --questions 3 --words 60 >> $S/t/oss/open2.log 2>&1
$PY open.py $S/t/oss/open2.jsonl "1 GB=$M,1000,,--power,full" --pause 2 --questions 2 --words 30 >> $S/t/oss/open2.log 2>&1
touch $S/t/oss/stop; wait; rm $S/t/oss/stop
cut -c1-420 $S/t/oss/open2.log; sort -k2 -n -r $S/t/oss/temps2.log | head -2; $S/temp; date
