"""What the real Home Assistant does today, read-only: python3 - CONFIG < tools/inventory.py on its machine, as root. No secret is printed."""
import json,sqlite3,collections,time,glob,re,os,sys
C=sys.argv[1].rstrip('/')+'/'; L=lambda f:json.load(open(C+'.storage/'+f))['data']
ent={e['entity_id']:e for e in L('core.entity_registry')['entities']}
db=sqlite3.connect('file:'+C+'home-assistant_v2.db?mode=ro',uri=True); db.execute('pragma query_only=1')
rows=db.execute('''select m.entity_id,s.state,a.shared_attrs,s.last_updated_ts,(select count(*) from states x where x.metadata_id=m.metadata_id) from states_meta m
 join states s on s.state_id=(select max(state_id) from states where metadata_id=m.metadata_id) left join state_attributes a on a.attributes_id=s.attributes_id''').fetchall()
st={r[0]:dict(state=r[1],attrs=json.loads(r[2] or '{}'),at=r[3],n=r[4]) for r in rows}
js=''.join(open(f,errors='ignore').read() for f in glob.glob(C+'www/maison/*.js'))
auto=open(C+'automations.yaml').read()+open(C+'scripts.yaml').read()
used_js=set(re.findall(r"\b(?:%s)\.[a-z0-9_]+"%'|'.join(sorted({e.split('.')[0] for e in ent}|{'weather','zone','sun','group'})),js)); 
known=set(ent)|set(st); dash=used_js&known; au={e for e in known if re.search(re.escape(e)+r'\b',auto)}
out={}
for e in sorted(known):
    r=ent.get(e,{}); s=st.get(e)
    if r.get('disabled_by'): continue
    out[e]=dict(platform=r.get('platform','(yaml)'),state=s and s['state'],attrs=s and s['attrs'],changes=s and s['n'],dash=e in dash,auto=e in au,hidden=bool(r.get('hidden_by')))
json.dump(out,open('/tmp/lava-inventory.json','w')); os.chmod('/tmp/lava-inventory.json',0o600); os.chown('/tmp/lava-inventory.json',1000,1000)
by=collections.defaultdict(list)
for e,x in out.items(): by[x['platform']].append((e,x))
print('dashboard',len(dash),'automations',len(au),'dash ids unknown',sorted(used_js-known)[:20])
for p,l in sorted(by.items(),key=lambda k:-len(k[1])):
    print('##',p,len(l),'dead',sum(x['state'] in(None,'unavailable','unknown') for _,x in l),'on dashboard',sum(x['dash'] for _,x in l)); print('  ',', '.join(('*' if x['dash'] else '')+('!' if x['auto'] else '')+e+('✗' if x['state'] in(None,'unavailable','unknown') else '') for e,x in l if x['dash'] or x['auto'] or p not in('mobile_app','dreame_vacuum','freebox'))[:1500])
print('days of history',(time.time()-db.execute('select min(last_updated_ts) from states').fetchone()[0])/86400, 'states',db.execute('select count(*) from states').fetchone()[0],'statistics',db.execute('select count(*) from statistics').fetchone()[0])
q=db.execute('''select json_extract(d.shared_data,'$.domain')||'.'||json_extract(d.shared_data,'$.service'),count(*) from events e join event_types t using(event_type_id) join event_data d using(data_id) where t.event_type='call_service' group by 1 order by 2 desc limit 40''').fetchall(); print('services called',q)
print('automation yaml ids',re.findall(r'^- id: .*|^  alias: .*',open(C+'automations.yaml').read(),re.M)); print('blueprint',glob.glob(C+'blueprints/**/*.yaml',recursive=True))
for f in ('homekit.*',): print([os.path.basename(x) for x in glob.glob(C+'.storage/'+f)])
