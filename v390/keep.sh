# keep.sh: for the scripts all.sh, which read it. KEEP is a place on huggingface.co that nobody else sees, like NAME/work. If this machine is signed in there (`hf auth login`), everything that took long goes there in the background, and another
# machine goes on with it. Without KEEP, or not signed in, nothing of that happens. W: the folder of the work, its name is that of the folder there.
step() { echo "== $(date +%H:%M:%S) $*"; }
signed() { [ -n "$KEEP" ] && hf auth whoami > /dev/null 2>&1; }
back() { signed || return 0; step "what is kept"; hf download $KEEP --include "$(basename $W)/*" ${SKIP:+--exclude "$SKIP"} --local-dir $(dirname $W) > /dev/null || echo "nothing is kept yet"; ls $W; }  # SKIP='*/parts/*': without the layers
keep() {  # files and folders of W, as they are now: links to them, since a file with new content is always a new file
  signed || return 0
  local f s more; for f in "$@"; do
    s=$(mktemp -d $W/keep.XXXX); cp -rl $W/$f $s/; more=(); [ -d $s/$f ] && more=(--exclude '*.tmp' --delete 'state-*')
    (flock 9; b=$(date +%s); for k in 1 2 3 4; do if hf upload $KEEP $s/$f $(basename $W)/$f --private "${more[@]}" > $W/keep.log 2>&1; then step "kept: $f, $(($(date +%s) - b)) s"; break; else echo "could not keep $f"; tail -3 $W/keep.log; sleep 60; fi; done; rm -rf $s) 9> $W/keep.lock &
  done
}
only() { if [ "$UNTIL" = card ]; then wait; step "the rest needs no graphics card"; exit 0; fi; }  # UNTIL=card stops here
