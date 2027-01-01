#!/bin/sh
# Follows the past as it is written, on a fresh database (or, with --real, a copy of the real one), then checks the file.
cd "$(dirname "$0")/.." || exit 1; pkill -x lava; sleep 0.3; umask 077; D=$HOME/.cache/lava/data-live; mkdir -p "$D"; rm -rf "${D:?}"/*
cp data/home.json ref/automations/automations.yaml "$D/"; [ "$1" = --real ] && cp --reflink=auto ref/real/history.db "$D/home-assistant_v2.db"
printf 'test-reference' | ./build/lava user "$D" Test test
setsid ./build/lava serve "$D" web release 18124 > build/log 2>&1 &
for i in 1 2 3 4 5 6 7 8 9; do sleep 0.5; curl -s -o /dev/null http://127.0.0.1:18124/ && break; done
cd ref || exit 1; node login.mjs http://127.0.0.1:18124 test test-reference token-lava.json >/dev/null; node live.mjs http://127.0.0.1:18124 token-lava.json
pkill -TERM -x lava; for i in 1 2 3 4 5 6 7 8 9; do pgrep -x lava >/dev/null || break; sleep 0.3; done; pgrep -x lava && echo "FAIL still running"
cat ../build/log; sqlite3 "$D/home-assistant_v2.db" "pragma integrity_check" "pragma foreign_key_check" "select 'run', * from recorder_runs order by run_id desc limit 1" "select 'kinds', group_concat(event_type) from event_types" "select 'states', count(*) from states" "select 'orphans', count(*) from states where old_state_id is not null and old_state_id not in (select state_id from states)"
