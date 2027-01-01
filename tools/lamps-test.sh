#!/bin/sh
# Serves data-home (made with tools/takeover.py) and switches the real lamps. It moves real things.
cd "$(dirname "$0")/.." || exit 1; pkill -x lava; sleep 0.3; umask 077
printf 'test-reference' | ./build/lava user data-home Test test
setsid ./build/lava serve data-home web release 18124 > build/log 2>&1 &
for i in 1 2 3 4 5 6 7 8 9; do sleep 0.5; curl -s -o /dev/null http://127.0.0.1:18124/ && break; done
cd ref || exit 1; node login.mjs http://127.0.0.1:18124 test test-reference token-lava.json >/dev/null; node lamps.mjs http://127.0.0.1:18124 token-lava.json ../data-home/devices.json
grep -E "VmRSS|VmHWM" /proc/"$(pgrep -x lava)"/status; cat ../build/log; [ "$1" = --keep ] || pkill -TERM -x lava
