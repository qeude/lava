#!/bin/bash
# Reads the devices of kind PLATFORM for a few seconds with Lava (it gives no order), and compares with the last states of the real Home Assistant.
# Usage: ref/compare.sh PLATFORM [SECONDS]
cd "$(dirname "$0")/.." || exit 1; umask 077; P=$1
. tools/house.env   # HOST and CONFIG: see tools/house.env.example
ssh "$HOST" "sudo python3 - '$CONFIG'" < tools/takeover.py > data-show/devices.json || exit 1
python3 - "$P" <<'P'
import json,sys
P=sys.argv[1]; p='data-show/devices.json'; d=json.load(open(p))
# Only the kind asked for: the others stay as they were last seen.
for k,v in {'plugs':[],'fans':[],'freebox':{},'sonos':[],'vacuum':{},'covers':{},'bluetooth':{},'midea':[]}.items():
    if k in d and k!={'meross_lan':'plugs','xiaomi_miio':'fans','dreame_vacuum':'vacuum','velux_active':'covers','govee_ble':'bluetooth','ember_mug':'bluetooth'}.get(P,P): d[k]=v
if d.get('bluetooth'): d['bluetooth']['bus']='build/bus'   # the Pi's, forwarded below
if d.get('covers'): d['covers']['password']=d['covers']['refresh']=''   # the real server's token is borrowed, never renewed
json.dump(d,open(p,'w'),ensure_ascii=False)
P
case $P in govee_ble|ember_mug) rm -f build/bus; ssh -o ExitOnForwardFailure=yes -N -L "$PWD/build/bus:/run/dbus/system_bus_socket" "$HOST" & trap 'kill $!' EXIT; sleep 2;; esac
python3 tools/show.py data-show
python3 - "$P" <<'P'
import json,sys
p='data-show/state.json'; d=json.load(open(p))
placed={x['entity'] for x in json.load(open('data-show/devices.json'))['placed']}
d['entities']=[e for e in d['entities'] if e['id'] not in placed]   # they are placed as at the first start
for e in d['entities']:
    if e['platform']==sys.argv[1]: e['state']='unavailable'; e['attrs']={'friendly_name':e['attrs']['friendly_name']}
json.dump(d,open(p,'w'),ensure_ascii=False)
P
(setsid ./build/lava serve data-show web release 18126 > build/log-show 2>&1 &); sleep "${2:-8}"; cat build/log-show
node ref/states.mjs http://127.0.0.1:18126 admin test-reference . > build/ours; echo "memory: $(ps -o rss= -C lava) KB"; pkill -x lava
ssh "$HOST" "sudo python3 - '$CONFIG' $P" > build/real <<'P'
import json,sqlite3,sys
b=sys.argv[1].rstrip('/')+'/'
db=sqlite3.connect('file:'+b+'home-assistant_v2.db?mode=ro',uri=True)
for e in json.load(open(b+'.storage/core.entity_registry'))['data']['entities']:
    if e['platform']!=sys.argv[2] or e['disabled_by']: continue
    r=db.execute("select s.state,a.shared_attrs from states_meta m join states s on s.state_id=(select max(state_id) from states where metadata_id=m.metadata_id) left join state_attributes a using(attributes_id) where m.entity_id=?",(e['entity_id'],)).fetchone()
    print(json.dumps([e['entity_id'],r and r[0],json.loads(r and r[1] or '{}')]))
P
python3 - <<'P'
import json
ours={l.split(' ')[0]:l.rstrip('\n').split(' ',1)[1] for l in open('build/ours')}
n=bad=0
for l in open('build/real'):
    i,s,a=json.loads(l); n+=1
    if i not in ours: print('MISSING',i,s); bad+=1; continue
    k=ours[i].index('{"'); os,oa=ours[i][:k].strip(),json.loads(ours[i][k:]); diff=[]
    if os!=s:
        try: same=float(os)==float(s)
        except (ValueError,TypeError): same=False
        if not same: diff.append(f'state real {s} ours {os}')
    for x,v in a.items():
        if x not in oa: diff.append(f'{x}: real {json.dumps(v)} ours has none')
        elif oa[x]!=v: diff.append(f'{x}: real {json.dumps(v)} ours {json.dumps(oa[x])}')
    more=[x for x in oa if x not in a]
    if diff: bad+=1
    print('DIFF' if diff else 'same',i,s,'; '.join(diff)[:600],('| only ours: '+', '.join(more)) if more else '')
print(n,'entities,',bad,'different')
P
