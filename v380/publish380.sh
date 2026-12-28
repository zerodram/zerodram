# The release 3.8.0: merge, tag, files. publish380.sh NUMBER-OF-THE-PULL-REQUEST
set -eu
R=zerodram/zerodram; P=$1; cd $S/big/mega
git fetch -q origin "v380:refs/remotes/origin/v380"; if [ "$(git rev-parse HEAD)" != "$(git rev-parse "refs/remotes/origin/v380")" ] || [ -n "$(git status --porcelain)" ]; then echo "not what was pushed"; exit 1; fi
if gh pr checks $P --repo $R | awk -F'\t' '$2 != "pass"' | grep -q .; then echo "not all checks have passed"; exit 1; fi
for f in ZeroDRAM-mac.zip ZeroDRAM-linux-x86_64.tar.gz ZeroDRAM-linux-aarch64.tar.gz; do [ -s $S/t/rel380/$f ] || { echo "missing: $f"; exit 1; }; done
if grep -q "{{" $S/release380.md; then echo "a number is missing in the text"; exit 1; fi
gh pr ready $P --repo $R
gh pr merge $P --repo $R --merge --match-head-commit $(git rev-parse HEAD) --subject "Version 3.8.0: conversations of a million tokens" --body "Everything that changed is in CHANGELOG.md."
sleep 3; git fetch -q origin main:refs/remotes/origin/main
[ -z "$(git diff --stat origin/main HEAD)" ] && echo "main is what was tested"
git -c user.name="ZeroDRAM research" -c user.email=research@localhost tag -a v3.8.0 -m "ZeroDRAM 3.8.0" origin/main
git push -q origin v3.8.0
gh release create v3.8.0 --repo $R --verify-tag --latest --title "ZeroDRAM 3.8.0: conversations of a million tokens" --notes-file $S/release380.md $S/t/rel380/ZeroDRAM-mac.zip $S/t/rel380/ZeroDRAM-linux-x86_64.tar.gz $S/t/rel380/ZeroDRAM-linux-aarch64.tar.gz
