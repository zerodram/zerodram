#!/bin/bash
# checks the page of a tree with the engines of Safari and Chrome
S=/private/tmp/claude-501/s/054643510231/scratchpad
python3 - "$1" <<'P'
import re, sys
s = open(sys.argv[1] + '/src/page.inc').read()
open('/private/tmp/claude-501/s/054643510231/scratchpad/t/doc/page.js', 'w').write(re.search('<script>(.*)</script>', s, re.S)[1])
P
/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -e "try { checkSyntax('$S/t/doc/page.js'); print('page: syntax ok') } catch (e) { print(e, e.line, e.column) }" 2>&1 | head -3
node -e 'try { new (require("vm").Script)(require("fs").readFileSync(process.argv[1], "utf8")) } catch (e) { console.log(e.stack.slice(0, 200)) }' $S/t/doc/page.js
