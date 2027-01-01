#!/bin/sh
# A restart keeps accounts, phones and states.
cd "$(dirname "$0")/.." || exit 1; timeout 60 tools/try.sh | tail -1; node ref/phone.mjs http://127.0.0.1:18124 ref/token-lava.json | grep -vE '^ok'; sleep 2.5
kill -9 "$(pgrep -x lava)"; setsid ./build/lava serve data web release 18124 > build/log 2>&1 & sleep 3.4
node --input-type=module -e '
import fs from "node:fs";const B="http://127.0.0.1:18124",c="https://home-assistant.io/iOS",r=JSON.parse(fs.readFileSync("ref/token-lava.json")).refresh_token;
const t=await(await fetch(B+"/auth/token",{method:"POST",body:new URLSearchParams({grant_type:"refresh_token",refresh_token:r,client_id:c})})).json();
const s=await(await fetch(B+"/api/states",{headers:{authorization:"Bearer "+t.access_token}})).json();console.log("after kill -9:",s.map(x=>x.entity_id+"="+x.state+(x.attributes.brightness?"@"+x.attributes.brightness:"")).join(" "));'
stat -c '%a %n' data/state.json
