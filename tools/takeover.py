# Reads the real Home Assistant's settings (never writes) and prints devices.json for Lava. It holds the devices' keys: keep it at mode 600.
#   ssh HOST 'sudo python3 - CONFIG' < tools/takeover.py > DIR/devices.json
import json,re,sqlite3,sys
C=sys.argv[1].rstrip('/')+'/'; read=lambda n:json.load(open(C+'.storage/'+n))['data']
entries=read('core.config_entries')['entries']; devices={d['id']:d for d in read('core.device_registry')['devices']}; ents=read('core.entity_registry')['entities']
by_id={e['id']:e['entity_id'] for e in ents}; name_of=lambda x:by_id.get(x,x)
db=sqlite3.connect(f'file:{C}home-assistant_v2.db?mode=ro',uri=True)
def friendly(e):
    r=db.execute("select a.shared_attrs from states s join states_meta m using(metadata_id) join state_attributes a using(attributes_id) where m.entity_id=? order by s.last_updated_ts desc limit 1",(e,)).fetchone()
    return (json.loads(r[0]).get('friendly_name') if r else None) or e
def mine(entry): return {e['unique_id'].split('_',1)[-1]:e['entity_id'] for e in ents if e['config_entry_id']==entry['entry_id'] and not e['disabled_by']}
out={'names':{},'plugs':[],'mirrors':[],'groups':[],'scripted':[],'fans':[]}
for x in entries:
    if x['disabled_by']: continue
    d,o,m=x['data'],x['options'],mine(x)
    if x['domain']=='meross_lan' and 'host' in d:
        dev=next(v for v in devices.values() if v['config_entry_id']==x['entry_id'])
        S=d['payload']['all']['system']; fw=S['firmware']['version']; sealed='Appliance.Encrypt.ECDHE' in d['payload']['ability']
        out['plugs'].append({'host':d['host'],'key':d['key'],'name':dev['name_by_user'] or dev['name'],'outlet':m.get('0',''),'signal':m.get('signal_strength',''),'dnd':m.get('dnd',''),'refresh':m.get('button_refresh',''),'reload':m.get('button_reload',''),'firmware':m.get('firmware_update',''),'version':fw,'uuid':S['hardware']['uuid'],'mac':S['hardware']['macAddress'],'sealed':sealed,'device':dev['id']})
    elif x['domain']=='xiaomi_miio' and d.get('model')=='dmaker.fan.p18':
        k={e['unique_id'].removesuffix(d['mac']).rstrip('_'):e for e in ents if e['config_entry_id']==x['entry_id'] and not e['disabled_by']}; i=lambda n:k[n]['entity_id'] if n in k else ''
        out['fans'].append({'host':d['host'],'token':d['token'],'device':k['']['device_id'],'fan':i(''),'angle':i('angle'),'timer':i('delay_off_countdown'),'buzzer':i('buzzer'),'lock':i('child_lock'),'led':i('led')})
    elif x['domain']=='switch_as_x':
        out['mirrors'].append({'entity':next(e['entity_id'] for e in ents if e['config_entry_id']==x['entry_id']),'source':name_of(o['entity_id']),'kind':o['target_domain']})
    elif x['domain']=='group':
        e=next(e for e in ents if e['config_entry_id']==x['entry_id'])
        out['groups'].append({'entity':e['entity_id'],'members':[name_of(i) for i in o['entities']],'all':bool(o.get('all')),'icon':e.get('icon') or ''})
for x in entries:
    if x['domain']=='template' and x['options'].get('template_type')=='switch' and not x['disabled_by']:
        o=x['options']; e=next(e for e in ents if e['config_entry_id']==x['entry_id']); one=lambda k:o[k][0]['action'].removeprefix('script.')
        assert all(len(o[k])==1 and o[k][0]['action'].startswith('script.') for k in('turn_on','turn_off'))
        out['scripted'].append({'entity':e['entity_id'],'state':o['value_template'],'on':one('turn_on'),'off':one('turn_off'),'icon':e.get('icon') or ''})
for p in out['plugs']:
    for k in('outlet','signal','dnd','refresh','reload','firmware'):
        if p[k]: out['names'][p[k]]=friendly(p[k])
for p in out['mirrors']+out['groups']+out['scripted']: out['names'][p['entity']]=friendly(p['entity'])
out['weather']=next((e['entity_id'] for x in entries if x['domain']=='met' and not x['disabled_by'] for e in ents if e['config_entry_id']==x['entry_id']),'')
# The sensors read from a web address (air_quality.yaml). They are in no registry: their names find them.
import yaml
known={}
for i,a in db.execute("select m.entity_id,(select a.shared_attrs from states s join state_attributes a using(attributes_id) where s.metadata_id=m.metadata_id order by s.last_updated_ts desc limit 1) from states_meta m where m.entity_id like 'sensor.%'"): known.setdefault(json.loads(a or '{}').get('friendly_name'),i)
out['readings']=[{'entity':known[x['name']],'url':x['resource'],'value':x['value_template'],'unit':x['unit_of_measurement'],'every':x.get('scan_interval',30)} for x in yaml.safe_load(open(C+'air_quality.yaml')) if x['platform']=='rest']
# The demo token of waqi.info answers Shanghai whatever the city asked. Open-Meteo gives the air of the place, with no key, on the same AQI scale. One decimal: about 10 km.
AIR={'AQI':'us_aqi','PM2.5':'pm2_5','PM10':'pm10','Ozone':'ozone','NO2':'nitrogen_dioxide'}; place=read('core.config')
for r,x in zip(out['readings'],[x for x in yaml.safe_load(open(C+'air_quality.yaml')) if x['platform']=='rest']):
    if '?token=demo' in x['resource']:
        r['url']=f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={place['latitude']:.1f}&longitude={place['longitude']:.1f}&current="+','.join(AIR.values())
        r['value']='{{ value_json.current.'+AIR[x['name'].split(' - ')[1]]+' }}'
for f in out['fans']:
    for q in('fan','angle','timer','buzzer','lock','led'): out['names'][f[q]]=friendly(f[q])
for r in out['readings']+[{'entity':out['weather']}]: out['names'][r['entity']]=friendly(r['entity'])
# What never changes in an entity: its settings in the registry, and the attributes its last state held.
FIXED=('state_class','unit_of_measurement','device_class','icon','tracking_type','source_type','mac','options','min','max','step','mode','pattern')
def last(e):
    r=db.execute("select s.state,a.shared_attrs from states s join states_meta m using(metadata_id) left join state_attributes a using(attributes_id) where m.entity_id=? order by s.last_updated_ts desc limit 1",(e,)).fetchone(); return (r[0],json.loads(r[1] or '{}')) if r else ('',{})
def placed(e,**more):
    a=last(e['entity_id'])[1]; t={k:v for k,v in {'unit_of_measurement':e['unit_of_measurement'],'device_class':e['device_class'] or e['original_device_class'],'icon':e['icon'] or e['original_icon']}.items() if v}
    t|={k:a[k] for k in FIXED if k in a}|(e['capabilities'] or {})
    if e['supported_features'] or e['entity_id'].split('.')[0] in('climate','cover','fan','light','media_player','vacuum','update','camera','humidifier','siren','lock','remote'): t['supported_features']=e['supported_features']
    out['placed'].append({'entity':e['entity_id'],'name':friendly(e['entity_id']),'platform':e['platform'],'device':e['device_id'] or '','attrs':json.dumps(t,ensure_ascii=False)}|more)
def alive(x): return [e for e in ents if e['config_entry_id']==x['entry_id'] and not e['disabled_by']]
out['placed']=[]
def address(d):
    # Devices found by themselves: their address is in this machine's neighbours, by the mac.
    import subprocess
    macs=[c[1].lower() for c in d['connections'] if c[0]=='mac']
    for l in subprocess.run(['ip','-4','neigh'],capture_output=True,text=True).stdout.splitlines():
        if any(m in l for m in macs): return l.split()[0]
    return ''
for x in entries:
    if x['disabled_by']: continue
    if x['domain']=='freebox':
        import re
        t=json.load(open(C+'.storage/freebox/'+re.sub('[^a-z0-9]+','_',x['data']['host'].lower())+'.conf')); b=out['freebox']={'base':f"https://{x['data']['host']}:{x['data']['port']}/api/v6/",'token':t['app_token'],'entities':{}}
        own=next(e['unique_id'].split(' ')[0] for e in alive(x) if ' ' in e['unique_id']); b['mac']=own
        for e in alive(x):
            u=e['unique_id']; placed(e); b['entities']['box' if u==own else u[len(own)+1:] if u.startswith(own) else 'host '+u]=e['entity_id']
out['sonos']=[]
for x in entries:
    if x['domain']!='sonos' or x['disabled_by']: continue
    dhcp={}
    for uid in {i[1] for d in devices.values() for i in d['identifiers'] if i[0]=='sonos'}:
        d=next(d for d in devices.values() if ['sonos',uid] in d['identifiers']); own=[e for e in alive(x) if e['unique_id'].startswith(uid)]
        for e in own: placed(e)
        out['sonos'].append({'host':address(d),'uid':uid,'model':d['model'],'entities':{e['unique_id'][len(uid)+1:]:e['entity_id'] for e in own}})
for x in entries:
    if x['domain']!='dreame_vacuum' or x['disabled_by']: continue
    import ast,re
    d=C+'custom_components/dreame_vacuum/'; lang=json.load(open(d+'translations/'+(read('core.config').get('language') or 'en')+'.json')); seen=lang['entity_component']['notification']['state']; errors=lang['entity']['sensor']['error']['state_attributes']['description']['state']
    codes={n:int(v) for n,v in re.findall(r'    ([A-Z0-9_]+) = (\d+)\n',re.search(r'class DreameVacuumErrorCode.*?\n\n\n',open(d+'dreame/types.py').read(),re.S)[0])}
    const=open(d+'dreame/const.py').read(); word=dict(re.findall(r'^(ERROR_[A-Z0-9_]+)(?:: Final)? = "([^"]+)"',const,re.M)); names=dict(re.findall(r'DreameVacuumErrorCode\.([A-Z0-9_]+): (ERROR_[A-Z0-9_]+)',const))
    texts={k:seen[k] for k in seen if re.match('cleanup_completed|(main_brush|side_brush|filter|sensor_dirty)_left',k)}
    for n,c in codes.items():
        w=word.get(names.get(n,''),'')
        if w: texts[f'name.{c}']=w; texts[f'error.{c}']=errors.get(w,w)
    mac=x['data']['mac']; b=out['vacuum']={'host':x['data']['host'],'token':x['data']['token'],'name':x['data']['name'],'texts':texts,'entities':{}}
    for e in alive(x):
        u=e['unique_id'][len(mac)+1:]
        if u.startswith('map_') and u!='map_rotation': continue   # the maps are not taken over
        st,a=last(e['entity_id'])
        keep={'vacuum':('schedule','carpet_sensitivity_list','cleaning_sequence','active_segments','rooms','firmware_version')}.get('vacuum' if u=='dreame_vacuum' else '',())
        still=u in('cleaning_history','firmware_version','map_rotation') or u.startswith('room_')
        placed(e,**({'state':st} if still and st not in('unavailable','') else {}))
        t=json.loads(out['placed'][-1]['attrs'])
        t|={k:v for k,v in a.items() if k in keep or (still and k not in('friendly_name',))}
        if u=='dreame_vacuum': t.pop('icon',None)
        out['placed'][-1]['attrs']=json.dumps(t,ensure_ascii=False)
        b['entities']['vacuum' if u=='dreame_vacuum' else u]=e['entity_id']
for x in entries:
    if x['disabled_by'] or x['domain'] not in('govee_ble','ember_mug'): continue
    b=out.setdefault('bluetooth',{'bus':'/run/dbus/system_bus_socket','adapter':'hci0'})
    mine={}
    for e in alive(x):
        k=e['unique_id'].split('-')[-1] if x['domain']=='govee_ble' else e['unique_id'].split(x['unique_id']+'_',1)[1]
        placed(e); mine[k]=e['entity_id']
    if x['domain']=='govee_ble': b|={'thermometer':x['unique_id'],'thermometer_entities':mine}
    else: b|={'mug':x['data']['address'],'mug_entities':mine,'keep':read('ember_mug').get('target_temp_bkp') or 0.0,'presets':x['options'].get('presets',{'latte':55.0,'cappuccino':56.0,'coffee':57.0,'black-tea':58.5,'green-tea':59.0})}
for x in entries:
    if x['disabled_by'] or x['domain']!='velux_active': continue
    d=x['data']; code=open(C+'custom_components/velux_active/api.py').read(); app=lambda k:re.search(rf'^DEFAULT_CLIENT_{k} *= *"([^"]+)"',code,re.M)[1]
    out['covers']={'client':app('ID'),'client_secret':app('SECRET'),'user':d['username'],'password':d['password'],'access':d['access_token'],'refresh':d['refresh_token'],'expires':d['token_expires_at'],'entities':{}}
    for e in alive(x): placed(e); out['covers']['entities'][e['unique_id']]=e['entity_id']
# An air conditioner put aside in Home Assistant stays aside: its keys are kept, and `entity` is empty.
for x in entries:
    if x['disabled_by'] or x['domain']!='midea_ac_lan' or x['data'].get('protocol')!=3: continue
    d=x['data']; own=[e for e in alive(x) if e['entity_id'].startswith('climate.')]
    out['midea']={'host':d['ip_address'],'port':d['port'],'device':d['device_id'],'token':d['token'],'key':d['key'],'model':d['model'],'subtype':d['subtype'],'entity':own[0]['entity_id'] if own else ''}
    for e in own: placed(e)
# Matter: its server keeps the keys and the nodes, and the entities come from them. Their entries are already in the registries.
for x in entries:
    if x['disabled_by'] or x['domain']!='matter': continue
    out['matter']={'url':x['data']['url']}
# Zigbee: the dongle keeps the network and its keys; the last known values come from ZHA's own memory.
ROLES={'1':'light','1-3':'identify','1-1':'battery','1-25-firmware_update':'firmware','1-8-on_off_transition_time':'on_off_transition_time','1-8-on_level':'on_level','1-8-start_up_current_level':'start_up_current_level','1-768-start_up_color_temperature':'start_up_color_temperature','1-6-StartUpOnOff':'start_up_behavior',**{'1-button_'+x:'button_'+x for x in('on','off','left','right')}}
for x in entries:
    if x['disabled_by'] or x['domain']!='zha': continue
    import os
    port=x['data']['device']['path']; port=next(('/dev/serial/by-id/'+n for n in os.listdir('/dev/serial/by-id') if os.path.realpath('/dev/serial/by-id/'+n)==os.path.realpath(port)),port)
    z=sqlite3.connect('file:'+C+'zigbee.db?mode=ro',uri=True); v=z.execute('pragma user_version').fetchone()[0]; out['zigbee']={'port':port}
    where={r[0]:r[1:] for r in z.execute(f'select ieee,nwk,last_seen from zigbee_devices_v{v}')}
    for ieee in {e['unique_id'][:23] for e in alive(x)}:
        own=[e for e in alive(x) if e['unique_id'].startswith(ieee)]; known={}; build=''
        for c,a,val in z.execute(f'select cluster_id,attr_id,value from attributes_cache_v{v} where ieee=? and status=0 and endpoint_id=1',(ieee,)):
            if (c,a)==(0,0x4000): build=str(val)
            elif isinstance(val,(int,float)): known[f'{c}:{a}']=int(val)
        nwk,seen=where[ieee]; roles={ROLES[e['unique_id'][24:]]:e['entity_id'] for e in own}
        for e in own: placed(e)
        seen=seen.timestamp() if hasattr(seen,'timestamp') else float(seen or 0)
        out['zigbee']['bulb' if 'light' in roles else 'remote']={'ieee':ieee,'id':own[0]['device_id'],'nwk':nwk,'seen':int(seen/1000 if seen>1e11 else seen),'build':build,'known':known,'entities':roles}
v=out['vault']={'entities':{}}
KEYS={'backup_manager_state':'state','next_scheduled_automatic_backup':'next','last_successful_automatic_backup':'success','last_attempted_automatic_backup':'attempted','last_successful_automatic_backup_size':'size','automatic_backup_event':'event','used_storage':'used','total_storage':'total','storage_total':'total','storage_used':'used','rpi_power':'power'}
for x in entries:
    if x['disabled_by'] or x['domain'] not in('backup','google_drive','rpi_power'): continue
    for e in alive(x):
        k=next((v for u,v in KEYS.items() if e['unique_id'].endswith(u)),''); assert k,e['unique_id']
        placed(e,state=last(e['entity_id'])[0]); v['entities'][k]=e['entity_id']
    if x['domain']=='google_drive':
        c=next(c for c in read('application_credentials')['items'] if c['domain']=='google_drive'); v|={'client':c['client_id'],'secret':c['client_secret'],'refresh':x['data']['token']['refresh_token']}
v['password']=read('backup')['config']['create_backup']['password'] or ''
print(json.dumps(out,ensure_ascii=False))
