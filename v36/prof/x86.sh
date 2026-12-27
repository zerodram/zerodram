export S=/private/tmp/claude-501/s/054643510231/scratchpad; cd $S/big/neural
ARCH=x86_64 NVCC=none taskpolicy -c utility ./build.sh $S/big/x86neural 2>&1 | grep -E "error|warning" -A5 | head -40
ls -la $S/big/x86neural | head; echo done
