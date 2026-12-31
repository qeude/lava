#!/bin/bash
# Gives the house to Lava, or back to Home Assistant. Home Assistant is stopped, never removed: its folder does not change.
# Usage: tools/switch.sh go | back | state      Run it only when the people at home know: both ways take about a minute.
# After "back", Home Assistant knows nothing of what happened meanwhile, except the history when asked: tools/switch.sh back --history
set -e -o pipefail; cd "$(dirname "$0")/.."; umask 077
. tools/house.env   # HOST and CONFIG: see tools/house.env.example
say(){ printf '\n== %s\n' "$*"; }
state(){ ssh "$HOST" 'echo "Home Assistant: $(sudo docker inspect -f "{{.State.Status}}" homeassistant)"; echo "Lava: $(systemctl --user is-active lava.service)"; curl -s -o /dev/null -w "port 8123: %{http_code}\n" -m 5 http://127.0.0.1:8123/manifest.json || true'; }
case $1 in
state) state;;
go)
  [ -x build/aarch64 ] || { echo "build/aarch64 is missing: tools/build.sh"; exit 1; }
  ssh "$HOST" 'test ! -e ~/lava/house' || { echo "$HOST still has ~/lava/house from another time: move it away first"; exit 1; }
  say "program and page"; ssh "$HOST" 'mkdir -p ~/lava ~/.config/systemd/user'
  rsync -a --delete web release "$HOST:lava/"; rsync -a build/aarch64 "$HOST:lava/lava"; rsync -a deploy/lava.service "$HOST:.config/systemd/user/"
  ssh "$HOST" 'command -v curl openssl python3 tar gzip >/dev/null && systemctl --user daemon-reload'
  say "Home Assistant stops"; ssh "$HOST" 'sudo docker stop -t 60 homeassistant'
  # From here on, any failure starts it again.
  trap 'say "it did not work: Home Assistant starts again"; ssh "$HOST" "systemctl --user disable --now lava.service; sudo docker start homeassistant"' ERR
  say "the house is read"; D=build/house-$(date +%Y%m%d-%H%M%S); tools/takeover.sh "$D"
  rsync -a --exclude=ha --exclude=people.json --exclude=entities.json "$D/" "$HOST:lava/house/"
  ssh "$HOST" 'set -e; umask 077; S='"$CONFIG"'; sudo python3 -I - "$S/home-assistant_v2.db" ~/lava/house/home-assistant_v2.db <<P
import sqlite3,sys
a=sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close()
P
  sudo chown -R "$(id -un):$(id -gn)" ~/lava/house; chmod -R go= ~/lava/house'
  say "Lava starts"; ssh "$HOST" 'systemctl --user enable --now lava.service; for i in $(seq 30); do curl -sf -o /dev/null -m 2 http://127.0.0.1:8123/manifest.json && exit 0; sleep 1; done; journalctl --user -u lava.service -n 20 --no-pager; exit 1'
  trap - ERR; state;;
back)
  ssh "$HOST" 'systemctl --user disable --now lava.service'
  # The history made meanwhile can go back with it: the file has the same format.
  if [ "$2" = --history ]; then ssh "$HOST" 'set -e; S='"$CONFIG"'; sudo cp -a "$S/home-assistant_v2.db" "$S/home-assistant_v2.db.before-lava"; sudo rm -f "$S/home-assistant_v2.db-wal" "$S/home-assistant_v2.db-shm"; sudo sh -c "cat $HOME/lava/house/home-assistant_v2.db > $S/home-assistant_v2.db"'; fi
  ssh "$HOST" 'mv ~/lava/house ~/lava/house-$(date +%Y%m%d-%H%M%S); sudo docker start homeassistant'; sleep 20; state;;
*) sed -n 2,4p "$0"; exit 2;;
esac
