export S=/private/tmp/claude-501/s/054643510231/scratchpad; cd $S/t/pair
for k in ${=ORDER:-1 0 1 0}; do while [ $($S/temp | cut -d. -f1) -gt 42 ]; do sleep 4; done; memory_pressure -Q | tail -1; ONLY=${ONLY:-2} /usr/bin/python3 api.py $S/big/scoutbuild auto 400 $k; done
