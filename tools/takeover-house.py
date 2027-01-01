# Reads the real Home Assistant's house (never writes) and prints a tar of what Lava keeps in its data folder: home.json, state.json (who may sign in and with what,
# the phones, the last state of every entity), bridge.json (Apple Home's pairings), image/ (the persons' pictures), the automations, and in ha/ what tools/registry.py needs.
# It holds every key of the house: keep it at mode 600.   ssh HOST 'sudo python3 - CONFIG' < tools/takeover-house.py | tar -C DIR -x
import base64,datetime,io,json,os,sqlite3,sys,tarfile
C=sys.argv[1].rstrip('/')+'/'; S=C+'.storage/'; whole=lambda n:json.load(open(S+n)); read=lambda n:whole(n)['data']
out=tarfile.open(fileobj=sys.stdout.buffer,mode='w|')
def put(name,x):
    b=json.dumps(x,ensure_ascii=False).encode(); i=tarfile.TarInfo(name); i.size=len(b); i.mode=0o600; out.addfile(i,io.BytesIO(b))
core=read('core.config'); entries=read('core.config_entries')['entries']; ents=read('core.entity_registry')['entities']; reg={e['entity_id']:e for e in ents}; devices=read('core.device_registry')['devices']
put('home.json',{'time_zone':core['time_zone'],'language':'fr' if core.get('language')=='fr' else 'en','version':open(C+'.HA_VERSION').read().strip(),'place':{'name':core['location_name'],'latitude':core['latitude'],'longitude':core['longitude'],'elevation':core['elevation'],'radius':core['radius']},'listen':'0.0.0.0','announce':True})
auth=read('auth'); persons=read('person')['items']; hashes={u['username']:base64.b64decode(u['password']).decode() for u in read('auth_provider.homeassistant')['users']}
users=[]
for p in persons:
    u=next(u for u in auth['users'] if u['id']==p['user_id']); name=next(c['data']['username'] for c in auth['credentials'] if c['user_id']==u['id'])
    assert u['is_active'] and not u['local_only'] and hashes[name].startswith('$2') and len(hashes[name])==60
    r=next((e for e in ents if e['platform']=='person' and e['unique_id']==p['id']),{})
    users.append({'id':u['id'],'name':p['name'],'username':name,'salt':'','hash':hashes[name],'rounds':0,'admin':u['is_owner'] or 'system-admin' in u['group_ids'],'picture':p.get('picture') or '','unseen':bool(r.get('disabled_by'))})
ours={u['id'] for u in users}; refresh=[]; moment=lambda s:int(datetime.datetime.fromisoformat(s).timestamp()*1e9) if s else 0
for t in auth['refresh_tokens']:
    if t['user_id'] not in ours: continue
    lasting=t['token_type']=='long_lived_access_token'
    refresh.append({'token':'' if lasting else t['token'],'client':t['client_id'] or t['client_name'] or '','user':t['user_id'],'id':t['id'],'key':t['jwt_key'],
      'name':t.get('client_name') or '','created':moment(t.get('created_at')),'used':moment(t.get('last_used_at')),'from':t.get('last_used_ip') or '','until':0 if lasting else int((t.get('expire_at') or 0)*1e9)})
order=[t for p in persons for t in p['device_trackers']]; phones=[]
for x in entries:
    if x['domain']!='mobile_app' or x['disabled_by']: continue
    d=x['data']; mine=[e for e in ents if e['config_entry_id']==x['entry_id']]; place=next(e['entity_id'] for e in mine if e['entity_id'].startswith('device_tracker.')); page=next(e['entity_id'] for e in mine if e['entity_id'].startswith('notify.'))
    phones.append({'webhook':d['webhook_id'],'secret':(d.get('secret') or '') if d.get('supports_encryption') else '','user':d['user_id'],'device':d['device_id'],'id':next(v['id'] for v in devices if x['entry_id'] in (v.get('config_entries') or [v.get('config_entry_id')])),'name':d['device_name'],
      **{k:d.get(k) or '' for k in('app_id','app_name','app_version','manufacturer','model','os_name','os_version')},'push_url':d['app_data'].get('push_url',''),'push_token':d['app_data'].get('push_token',''),
      'sensors':[{'unique':e['unique_id'].removeprefix(d['webhook_id']+'_'),'entity':e['entity_id'],'off':bool(e['disabled_by'])} for e in mine if e['entity_id'].split('.')[0] in('sensor','binary_sensor')],'place':place,'service':'mobile_app_'+page.split('.')[1]})
phones.sort(key=lambda p:order.index(p['place']) if p['place'] in order else 99)
data={'system/'+k:json.dumps(v,ensure_ascii=False) for k,v in read('frontend.system_data').items()}
for u in users:
    if os.path.exists(S+'frontend.user_data_'+u['id']): data.update({u['id']+'/'+k:json.dumps(v,ensure_ascii=False) for k,v in read('frontend.user_data_'+u['id']).items()})
# What Lava does not have: the updates of the add-ons (followed by hand every month), the assistant, the vacuum's maps.
LEFT=('marketplace','google_translate','conversation','sun','ping','speedtestdotnet')
kept={x['state']['entity_id']:x['state'] for x in read('core.restore_state')}
db=sqlite3.connect(f'file:{C}home-assistant_v2.db?mode=ro',uri=True); every=[]; ns=lambda t:int(t*1e9)
for id,state,at,seen,attrs in db.execute("select m.entity_id,s.state,coalesce(s.last_changed_ts,s.last_updated_ts),s.last_updated_ts,a.shared_attrs from states_meta m join states s on s.state_id=(select state_id from states where metadata_id=m.metadata_id order by last_updated_ts desc limit 1) left join state_attributes a using(attributes_id)"):
    r=reg.get(id,{}); kind=id.split('.')[0]
    if state is None or r.get('disabled_by') or r.get('platform') in LEFT or kind in('zone','sun','person') or (kind=='camera' and r.get('platform')=='dreame_vacuum'): continue
    a={**(r.get('capabilities') or {}),**(kept.get(id,{}).get('attributes') or {}),**json.loads(attrs or '{}')}
    if r.get('supported_features'): a.setdefault('supported_features',r['supported_features'])
    every.append({'id':id,'name':a.get('friendly_name') or id,'platform':r.get('platform',''),'device':r.get('device_id') or '','state':state,'attrs':{k:json.dumps(v,ensure_ascii=False) for k,v in a.items()},'changed':ns(at),'updated':ns(seen),'context':'01'+'0'*24,'by':''})
put('state.json',{'instance':read('core.uuid')['uuid'],'users':users,'refresh':refresh,'phones':phones,'entities':every,'data':data,'off':[e['entity_id'] for e in ents if e['platform'] in('automation','script') and e['disabled_by']]})
b=next(x for x in entries if x['domain']=='homekit' and os.path.exists(S+f"homekit.{x['entry_id']}.aids")); h=whole(f"homekit.{b['entry_id']}.state")
raw=lambda i:bytes.fromhex(h['client_uuid_to_bytes'][i]).decode() if i in h.get('client_uuid_to_bytes',{}) else i.upper()
put('bridge.json',{'name':b['data']['name'],'port':b['data']['port'],'mac':h['mac'],'version':h['config_version']+1,'setup':'','pin':'','seed':h['private_key'],'clients':[{'id':raw(i),'key':k,'admin':bool(h['client_properties'].get(i,{}).get('permissions',0)&1)} for i,k in h['paired_clients'].items()]})
put('ha/options.json',b['options']); put('ha/entry.json',b['entry_id'])
def clean(i): i.uid=i.gid=0; i.uname=i.gname=''; return None if '.bak' in i.name or '.migration' in i.name else i
for n in('automations.yaml','scripts.yaml','blueprints','image'): out.add(C+n,n,filter=clean)
for n in sorted(os.listdir(S)):
    if n in('core.entity_registry','core.device_registry','core.area_registry','core.floor_registry','core.label_registry','core.category_registry','core.config_entries','core.config') or n.startswith(f"homekit.{b['entry_id']}."): out.add(S+n,'ha/.storage/'+n,filter=clean)
out.close()
