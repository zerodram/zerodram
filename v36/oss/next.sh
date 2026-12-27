# waits for the measurement of the heat, then compares the answers alone
source $S/ossenv.sh
taskpolicy -c utility $PY $S/t/oss/check3.py $S/t/hf/oss $S/t/oss/gpt-oss-20b.zdram $S/t/oss/chats.npz $(for k in it en eu ru zh ar code math; do echo ${k}_8 ${k}_9; done) > $S/t/oss/check3.1.log 2>&1
tail -17 $S/t/oss/check3.1.log
$S/temp; date
