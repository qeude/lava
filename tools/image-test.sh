#!/bin/bash
# The steps of the README, on a fresh volume: a house, somebody who signs in, and the page.   Usage: tools/image-test.sh IMAGE
set -euo pipefail; cd "$(dirname "$0")/.."; IMAGE=$1 V=lava-test-$$ DOCKER=${DOCKER:-docker}
trap '$DOCKER rm -f $V >/dev/null 2>&1 || true; $DOCKER volume rm $V >/dev/null' EXIT
$DOCKER volume create $V >/dev/null
$DOCKER run --rm -v $V:/house "$IMAGE" new Europe/Paris 48.85 2.35
printf test-password | $DOCKER run -i --rm -v $V:/house "$IMAGE" user Alice alice
$DOCKER run -d --name $V -p 127.0.0.1::8123 -v $V:/house "$IMAGE" >/dev/null
B=http://$($DOCKER port $V 8123/tcp | head -1)
for _ in $(seq 50); do curl -sf -o /dev/null "$B/manifest.json" && break; sleep .2; done
curl -sf "$B/" | grep -q '<title>Lava</title>'
T=$(ref/login.sh "$B" alice test-password); [ -n "$T" ]
curl -sf -H "Authorization: Bearer $T" "$B/api/config" | grep -q '"language":"en"'
curl -sf -H "Authorization: Bearer $T" "$B/api/states/person.alice" | grep -q '"state"'
# A module, added to the house that runs.
$DOCKER cp examples/modules/desk $V:/tmp/desk
$DOCKER exec $V lava module add /tmp/desk | grep -q '"added": "desk"'
for _ in $(seq 50); do curl -sf -H "Authorization: Bearer $T" "$B/api/states/light.desk" | grep -q '"state"' && break; sleep .2; done
curl -sf -H "Authorization: Bearer $T" "$B/api/states/light.desk" | grep -q '"state": *"off"'
$DOCKER exec $V lava module list | grep -q '"running": true'
echo "the image works"
