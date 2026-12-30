#!/bin/bash
# take.sh NAME MODEL MEMORY(MB) "QUESTION" [WIDTH HEIGHT]: one take. The pictures go to $S/t/film/NAME
export S=/private/tmp/claude-501/s/054643510231/scratchpad; F=$S/t/film; B=${B:-$S/t/win/b7}; O=$F/$1; rm -rf "$O"; mkdir -p "$O"
P=47561; export ZERODRAM_CACHE=$S/t/small/cache-film
mkfifo "$O/life"; exec 9<>"$O/life"
"$B/zerodram" serve "$S/t/rel382/models/$2" --port $P ${3:+--memory $3} --power auto --tied < "$O/life" 9>&- > "$O/server.txt" 2>&1 &
server=$!
for i in $(seq 200); do curl -s -o /dev/null http://127.0.0.1:$P/health && break; sleep .1; done
Q=$(/usr/bin/python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$4")
J=$(/usr/bin/python3 -c "import base64, sys; s=open(sys.argv[1]).read(); print(s.replace('QUESTION', sys.argv[2], 1).replace('REST', '2500').replace('BYTES', base64.b64encode(open(sys.argv[3], 'rb').read()).decode() if len(sys.argv) > 3 else '').replace('NAME', sys.argv[-1].split('/')[-1]))" $F/${SCENE:-scene.js} "$Q" $FILE)
perl -e 'alarm 110; exec @ARGV' $F/film http://127.0.0.1:$P/ "$O" ${5:-1160} ${6:-780} "$J" ${RATE:-12} -AppleLanguages '(en)' 9>&-
exec 9>&-; wait $server; rm "$O/life"
