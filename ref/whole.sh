#!/bin/bash
# Runs the whole house of DIR (made by tools/takeover.sh DIR --trial: it orders nothing) for SECONDS, then compares every entity with the real Home Assistant's.
cd "$(dirname "$0")/.." || exit 1; umask 077; D=$1; PORT=18130
. tools/house.env   # HOST and CONFIG: see tools/house.env.example
grep -q '"mute": true' "$D/home.json" || { echo "$D is not a trial"; exit 1; }
rm -f build/bus; ssh -o ExitOnForwardFailure=yes -N -L "$PWD/build/bus:/run/dbus/system_bus_socket" "$HOST" & T=$!; trap 'kill $T $L' EXIT; sleep 1
sed -i 's|"/run/dbus/system_bus_socket"|"build/bus"|' "$D/devices.json"
MALLOC_ARENA_MAX=1 MALLOC_TRIM_THRESHOLD_=131072 ./build/lava serve "$D" web release $PORT > build/log-whole 2>&1 & L=$!
sleep "${2:-45}"; echo "memory: $(for p in $L $(pgrep -P $L); do echo "$(cat /proc/$p/comm) $(awk '/^Pss:/{print $2}' /proc/$p/smaps_rollup) KB;"; done | tr '\n' ' ')"
curl -s -H "Authorization: Bearer $(python3 ref/ticket.py "$D")" http://127.0.0.1:$PORT/api/states > build/whole-ours
ssh "$HOST" "sudo python3 - '$CONFIG'" > build/whole-real <<'P'
import json,sqlite3,sys
b=sys.argv[1].rstrip('/')+'/'; off={e['entity_id'] for e in json.load(open(b+'.storage/core.entity_registry'))['data']['entities'] if e['disabled_by']}
db=sqlite3.connect('file:'+b+'home-assistant_v2.db?mode=ro',uri=True)
for i,s,a in db.execute("select m.entity_id,s.state,a.shared_attrs from states_meta m join states s on s.state_id=(select state_id from states where metadata_id=m.metadata_id order by last_updated_ts desc limit 1) left join state_attributes a using(attributes_id)"):
    if s is not None and i not in off: print(json.dumps([i,s,json.loads(a or '{}')]))
P
python3 ref/whole.py
