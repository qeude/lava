#!/bin/sh
# Compares the answers about the past with the reference's: tools/history-test.sh [--keep]. Needs ref/real/history (private).
cd "$(dirname "$0")/.." || exit 1; pkill -x lava; sleep 0.3; umask 077; D=$HOME/.cache/lava/data-hist; mkdir -p "$D"; rm -f "$D"/*
cp data/home.json "$D/"; cp --reflink=auto ref/real/history.db "$D/home-assistant_v2.db"
python3 - "$D" <<'P'
import json,sys,time
now=time.time_ns(); d=sys.argv[1]
j=lambda v:json.dumps(v,ensure_ascii=False)
json.dump({'instance':'0'*32,'users':[],'refresh':[],'phones':[],'data':{},'entities':[{'id':e['entity_id'],'name':'','platform':'','device':'','state':e['state'],'attrs':{k:j(v) for k,v in e['attributes'].items()},'changed':now,'updated':now,'context':'01B70DDDB0A0C326CD05392E8C','by':''} for e in json.load(open('ref/real/history/entities.json'))]},open(d+'/state.json','w'))
P
printf 'test-reference' | ./build/lava user "$D" Test test
setsid ./build/lava serve "$D" web release 18124 > build/log 2>&1 &
for i in 1 2 3 4 5 6 7 8 9; do sleep 0.5; curl -s -o /dev/null http://127.0.0.1:18124/ && break; done; cd ref || exit 1; node login.mjs http://127.0.0.1:18124 test test-reference token-lava.json >/dev/null; node history.mjs http://127.0.0.1:18124 token-lava.json
grep -E 'VmRSS|VmHWM' /proc/"$(pgrep -x lava)"/status; cat ../build/log
[ "$1" = --keep ] || pkill -x lava
