#!/bin/bash
# A fresh server on PORT, and everything hostile.mjs can think of.   hostile.sh [PORT] [SECONDS] [SEED]
set -eu; cd "$(dirname "$0")/.."; PORT=${1:-18170} D=build/hostile-${1:-18170}; rm -rf "$D"; mkdir -p "$D"
echo '{"time_zone":"Europe/Paris","version":"2026.12.4","listen":"127.0.0.1","announce":false,"trial":true,"place":{"name":"Test","latitude":48.85,"longitude":2.35,"elevation":35,"radius":100}}' > "$D/home.json"
echo password-one | ./build/lava user "$D" Alice alice > /dev/null; echo password-two | ./build/lava user "$D" Guest guest > /dev/null
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); [u.update(admin=u["username"]!="guest") for u in d["users"]]; json.dump(d,open(p,"w"))' "$D/state.json"
./build/lava serve "$D" web release "$PORT" > "$D/log" 2>&1 & L=$!; trap 'kill $L 2>/dev/null; wait $L 2>/dev/null; tail -3 "$D/log"' EXIT; sleep 2
node ref/hostile.mjs "http://127.0.0.1:$PORT" alice password-one guest password-two "${2:-40}" "${3:-1}"
