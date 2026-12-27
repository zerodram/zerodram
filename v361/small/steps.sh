S=/private/tmp/claude-501/s/054643510231/scratchpad
for s in "$@"; do echo "--- step $s"; sleep 12; ZD_STEP=$s ZD_LAPS=/dev/null BUILD=$S/t/prof/rt2build P=auto SCRIPT=like.py perl -e 'alarm 100; exec @ARGV' $S/t/small/try.sh -- 3600 3600 1200 -30; done
