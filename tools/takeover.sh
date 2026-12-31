#!/bin/bash
# Fills DIR (which must not exist yet) with everything Lava needs to be the house, read from the real Home Assistant, which is only read.
# Usage: tools/takeover.sh DIR [--trial]   A trial stays on this machine: it announces nothing, gives no order to any device nor phone, listens to itself only, and borrows Velux's token without renewing it.
set -e -o pipefail; cd "$(dirname "$0")/.."; umask 077; D=$1; mkdir "$D"
. tools/house.env   # HOST and CONFIG: see tools/house.env.example
ssh "$HOST" "sudo python3 - '$CONFIG'" < tools/takeover-screen.py | tar -C "$D" -x &
ssh "$HOST" "sudo python3 - '$CONFIG'" < tools/takeover.py > "$D/devices.json" &
ssh "$HOST" "sudo python3 - '$CONFIG'" < tools/takeover-house.py | tar -C "$D" -x &
wait %1; wait %2; wait %3
python3 - "$D" <<'P'
import json,sys
D=sys.argv[1]+'/'; json.dump([[e['id'],e['state'],{k:json.loads(v) for k,v in e['attrs'].items()}] for e in json.load(open(D+'state.json'))['entities']],open(D+'ha/states.json','w'))
P
R="sudo docker run --rm --network none --entrypoint python3 -v $(realpath "$D")/ha:/hk -v $PWD/tools:/tools:ro ghcr.io/home-assistant/home-assistant:2026.12.4"
$R /tools/registry.py > "$D/ha/log" 2>&1 || { tail -5 "$D/ha/log"; exit 1; }
$R /tools/homekit.py "$(tr -d '"' < "$D/ha/entry.json")" >> "$D/ha/log" 2>&1 || { tail -5 "$D/ha/log"; exit 1; }
sudo chown -R "$(id -u):$(id -g)" "$D/ha"
cp -r "$D/ha/out/." "$D/"; cp "$D/ha/accessories.json" "$D/"
[ "$2" = --trial ] && python3 - "$D" <<'P'
import json,sys
D=sys.argv[1]+'/'
h=json.load(open(D+'home.json')); h|={'listen':'127.0.0.1','announce':False,'mute':True}; json.dump(h,open(D+'home.json','w'))
d=json.load(open(D+'devices.json')); d['covers']['password']=d['covers']['refresh']=''; json.dump(d,open(D+'devices.json','w'),ensure_ascii=False)
b=json.load(open(D+'bridge.json')); b['port']=21099; json.dump(b,open(D+'bridge.json','w'))
P
echo "$D: $(find "$D" -type f | wc -l) files, $(du -sh "$D" | cut -f1)"
