# Reads the real Home Assistant's screens (never writes) and prints a tar of what Lava puts in its data folder: www/ (the cards), results/ (dashboards, resources,
# themes), people.json (each person's preferences) and entities.json (the last state of every entity). It says who is home: keep it at mode 600.
#   ssh HOST 'sudo python3 - CONFIG' < tools/takeover-screen.py | tar -C DIR -x
import io,json,os,sqlite3,sys,tarfile,yaml
C=sys.argv[1].rstrip('/')+'/'; read=lambda n:json.load(open(C+'.storage/'+n))['data']
out=tarfile.open(fileobj=sys.stdout.buffer,mode='w|')
def put(name,x):
    b=json.dumps(x,ensure_ascii=False).encode(); i=tarfile.TarInfo(name); i.size=len(b); i.mode=0o600; out.addfile(i,io.BytesIO(b))
def file(i): i.uid=i.gid=0; i.uname=i.gname=''; return None if '.bak' in i.name else i
out.add(C+'www','www',filter=file)
boards=read('lovelace_dashboards')['items']; put('results/lovelace.dashboards.list.json',boards)
for b in boards: put(f"results/lovelace.config.{b['url_path']}.json",read('lovelace.'+b['id'])['config'])
P=lambda n,c,**x:{'component_name':c,'icon':None,'title':None,'config':None,'url_path':n,'require_admin':False,'show_in_sidebar':False,'config_panel_domain':None,'default_visible':True,**x}
put('results/get_panels.json',{**{b['url_path']:P(b['url_path'],'lovelace',icon=b['icon'],title=b['title'],config={'mode':'storage'},show_in_sidebar=b['show_in_sidebar'],require_admin=b['require_admin']) for b in boards},**{n:P(n,n,show_in_sidebar=True) for n in('profile','notfound')}})
# The vacuum's map card comes with its add-on, and no screen shows it.
put('results/lovelace.resources.json',[r for r in read('lovelace_resources')['items'] if not r['url'].startswith('/dreame_vacuum/')])
# What the window of an entity says of its integration. Nothing of what lets in: neither keys nor addresses.
put('registry/integrations.json',[{**{k:e.get(k) for k in('entry_id','domain','title','source','pref_disable_new_entities','pref_disable_polling','disabled_by')},'state':'not_loaded' if e.get('disabled_by') else 'loaded','supports_options':False,'supports_remove_device':False,'supports_unload':False,'supports_reconfigure':False,'supported_subentry_types':{},'reason':None,'error_reason_translation_domain':None,'error_reason_translation_key':None,'error_reason_translation_placeholders':None,'num_subentries':0} for e in read('core.config_entries')['entries']])
themes={}
for root,_,names in os.walk(C+'themes'):
    for n in names:
        if n.endswith('.yaml'): themes.update(yaml.safe_load(open(root+'/'+n)) or {})
put('results/frontend.get_themes.json',{'themes':themes,'default_theme':'default','default_dark_theme':None})
users={u['id']:u['name'] for u in read('auth')['users']}
put('people.json',{users[n.rsplit('_',1)[1]]:read(n) for n in os.listdir(C+'.storage') if n.startswith('frontend.user_data_') and n.rsplit('_',1)[1] in users})
reg={e['entity_id']:e for e in read('core.entity_registry')['entities']}
db=sqlite3.connect(f'file:{C}home-assistant_v2.db?mode=ro',uri=True); ents=[]
for id,state,at,seen,attrs in db.execute("select m.entity_id,s.state,coalesce(s.last_changed_ts,s.last_updated_ts),s.last_updated_ts,a.shared_attrs from states_meta m join states s on s.state_id=(select state_id from states where metadata_id=m.metadata_id order by last_updated_ts desc limit 1) left join state_attributes a using(attributes_id)"):
    if state is None or (r:=reg.get(id,{})).get('disabled_by'): continue
    # What the history leaves out and the registry knows: the modes, the limits, what the device can do.
    a={**(r.get('capabilities') or {}),**json.loads(attrs or '{}')}
    if r.get('supported_features'): a.setdefault('supported_features',r['supported_features'])
    ents.append({'id':id,'platform':r.get('platform',''),'state':state,'attrs':a,'changed':at,'updated':seen})
put('entities.json',ents); out.close()
