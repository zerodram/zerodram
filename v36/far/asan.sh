# Builds with the memory checker, then all kinds of small models with limits that are too small for the whole text
cd $S/big/neural; rm -rf $S/t/far/asan; NVCC=none ./build.sh $S/t/far/asan -g -O1 -fsanitize=address -fno-omit-frame-pointer > $S/t/far/asan.build 2>&1 || { tail -5 $S/t/far/asan.build; exit 1; }
cd $S/t/far; . $S/nenv.sh
for k in mixed experts dense older; do
    L=$(/usr/bin/python3 -W ignore -c "
import zerodram as zd
m = zd.Model('$S/t/far/$k.zdram', None, 0, 1); print(m.stats()['least'])")
    for mb in ${=1}; do
        CFLOG_FORCE_DISABLE_STDERR=YES ./main.asan $k.zdram $((L + mb * 1048576)) 12000 64 > asan.log 2>&1
        echo "$k $mb exit $? $(grep -v Warning asan.log | grep -E 'helped|ERROR|SUMMARY' | cut -c1-150 | tr '\n' ' ')"
    done
done
