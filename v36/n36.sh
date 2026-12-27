export S=/private/tmp/claude-501/s/054643510231/scratchpad; cd $S/big/neural
rm -rf $S/t/app36 && mkdir -p $S/t/app36 && taskpolicy -c utility ./app.sh $S/t/app36 2>&1 | tail -1
export PYTHONPATH=$S/big/neural/python
MOST=3 ZERODRAM_APP=$S/t/app36/ZeroDRAM.app taskpolicy -c utility zsh $S/big/lab/check.sh $S/big/neural $S/big/finalbuild n36 > $S/t/n36.log 2>&1
tail -25 $S/t/n36.log
