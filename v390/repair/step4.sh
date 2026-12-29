# variants against the exact file: step4.sh "KINDS" VARIANT.. (all kinds: ""). On the fast cores, cool
export S=/private/tmp/claude-501/s/054643510231/scratchpad; cd $S/t/v2 || exit 1; export PYTHONPATH=$S/big/joint/python ZERODRAM_LIBRARY=$S/t/rel381/b/libzerodram.dylib VECLIB_MAXIMUM_THREADS=2
export ONLY="$1"; shift
for v in $@; do f=$S/t/v2/v-$v.zdram; [ -f $f ] || /usr/bin/python3 mend2.py pick all.zdram $f pick-$v.npy; nice -n 5 /usr/bin/python3 -u kl2.py read $f keep.npz exact$v 2>&1 | tail -1; $S/temp; done; date
