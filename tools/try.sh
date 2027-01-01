#!/bin/sh
# Starts a fresh server on port 18124 and drives it like the interface and the app do.
cd "$(dirname "$0")/.." || exit 1; pkill -x lava; sleep 0.2; rm -f data/state.json; umask 077
printf 'test-reference' | ./build/lava user data Test test
setsid ./build/lava serve data web release 18124 > build/log 2>&1 &
sleep 0.5; cd ref || exit 1; node login.mjs http://127.0.0.1:18124 test test-reference token-lava.json
CLIENT=https://home-assistant.io/iOS node wsdump.mjs http://127.0.0.1:18124 token-lava.json out-ws.json > /dev/null
LAMP=1 node record.mjs http://127.0.0.1:18124 out-ui test test-reference
