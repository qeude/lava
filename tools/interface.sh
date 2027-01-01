#!/bin/bash
# Makes web/ and release/, the official interface and its texts, from the official Home Assistant image. You need no Home Assistant of your own.
# It starts a throwaway one in Docker, asks it, and removes it. Needs docker and node 24.   Usage: tools/interface.sh [WEB RELEASE]
set -euo pipefail; cd "$(dirname "$0")/.."
WEB=${1:-web} RELEASE=${2:-release} DOCKER=${DOCKER:-docker}
VERSION=$(sed -n 's/^const FOLLOWED: str = "\([^"]*\)".*/\1/p' src/main.blood)
# The image of that version, by its digest: what is published must not change under us.
IMAGE=ghcr.io/home-assistant/home-assistant:$VERSION@$(cat tools/interface.digest)
if [ -e "$WEB" ] || [ -e "$RELEASE" ]; then echo "$WEB or $RELEASE is already there: move it away first"; exit 1; fi
T=$(mktemp -d); C=
trap '[ -z "$C" ] || $DOCKER rm -f "$C" >/dev/null; rm -rf "$T"' EXIT
printf 'default_config:\ndemo:\n' > "$T/configuration.yaml"
C=$($DOCKER create -p 127.0.0.1::8123 "$IMAGE"); $DOCKER cp -q "$T/configuration.yaml" "$C:/config/configuration.yaml"; $DOCKER start "$C" >/dev/null
BASE=http://$($DOCKER port "$C" 8123/tcp | head -1)
node ref/onboard.mjs "$BASE" "$T/token.json" en
P=$($DOCKER exec "$C" python3 -c 'import hass_frontend, os; print(os.path.dirname(hass_frontend.__file__))')
mkdir "$T/front"; $DOCKER exec "$C" tar -C "$P" -cf - . | tar -C "$T/front" -xf -
node tools/release.mjs "$BASE" "$T/token.json" "$T/front" "$WEB" "$RELEASE"
$DOCKER exec "$C" sh -c "cat $P/../home_assistant_frontend-*.dist-info/licenses/LICENSE.md" > "$WEB/LICENSE-home-assistant-frontend.md"
echo "$WEB: $(du -sh "$WEB" | cut -f1), $RELEASE: $(du -sh "$RELEASE" | cut -f1)"
