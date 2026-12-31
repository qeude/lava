# Fills DIR (made by takeover-screen.py) so that the screen can be looked at before every device is connected: the last known states.
# Usage: python3 tools/show.py DIR   once the users exist (lava user DIR NAME USERNAME)
import json,sys
D=sys.argv[1]+'/'; read=lambda n:json.load(open(D+n)); s=read('state.json'); ns=lambda t:int(t*1e9)
s['entities']=[{'id':e['id'],'name':e['attrs'].get('friendly_name') or e['id'],'platform':e['platform'],'device':'','state':e['state'],'attrs':{k:json.dumps(v,ensure_ascii=False) for k,v in e['attrs'].items()},'changed':ns(e['changed']),'updated':ns(e['updated']),'context':'01'+'0'*24,'by':''} for e in read('entities.json')]
for u in s['users']:
    for k,v in read('people.json').get(u['name'],{}).items(): s['data'][u['id']+'/'+k]=json.dumps(v,ensure_ascii=False)
json.dump(s,open(D+'state.json','w'),ensure_ascii=False)
