#!/bin/bash
# Prints an access token of BASE for USER and PASSWORD.
J='content-type: application/json'; F=$(curl -s -H "$J" "$1/auth/login_flow" -d "{\"client_id\":\"$1/\",\"handler\":[\"homeassistant\",null],\"redirect_uri\":\"$1/\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["flow_id"])')
C=$(curl -s -H "$J" "$1/auth/login_flow/$F" -d "{\"client_id\":\"$1/\",\"username\":\"$2\",\"password\":\"$3\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["result"])')
curl -s "$1/auth/token" -d grant_type=authorization_code -d "code=$C" --data-urlencode "client_id=$1/" | python3 -c 'import json,sys;print(json.load(sys.stdin)["access_token"])'
