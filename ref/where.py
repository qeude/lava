# A phone moves about, on the reference and on Lava: what its tracker, its sensors, its person and the home zone say after each step must be the same.
# Usage: ref/where.py BASE TOKEN BASE TOKEN   (Lava on a trial folder: the phone stays registered there)
import json,sys,urllib.request,time
def ask(S,p,b=None,m=None):
    r=urllib.request.Request(S[0]+p,json.dumps(b).encode() if b is not None else None,{'Authorization':'Bearer '+S[1],'Content-Type':'application/json'},method=m)
    try: r=urllib.request.urlopen(r,timeout=10)
    except urllib.error.HTTPError as e: r=e
    t=r.read(); return json.loads(t) if t else None
N='Essai '+str(int(time.time())%100000); T=N.lower().replace(' ','_')
STEPS=[('update_location',lambda a,o:{'gps':[a,o],'gps_accuracy':12.5,'battery':80,'altitude':35.2,'speed':1,'course':90,'vertical_accuracy':3}),
('update_location',lambda a,o:{'gps':[a+.01,o],'gps_accuracy':10}),('update_location',lambda a,o:{'gps':[a+.01,o],'gps_accuracy':2000,'battery':79}),
('update_location',lambda a,o:{'in_zones':[],'gps':[a,o],'gps_accuracy':5,'location_name':'home'}),('update_location',lambda a,o:{'in_zones':['zone.home'],'gps':[a+.05,o],'gps_accuracy':5}),
('update_location',lambda a,o:{'location_name':'home'}),('update_location',lambda a,o:{'location_name':'not_home','battery':5}),('update_location',lambda a,o:{'location_name':'Bureau'}),('update_location',lambda a,o:{'gps':[a,o],'gps_accuracy':0}),
('register_sensor',lambda a,o:{'type':'sensor','name':'Battery Level','unique_id':'battery_level','state':88,'unit_of_measurement':'%','device_class':'battery','state_class':'measurement','icon':'mdi:battery','entity_category':'diagnostic','attributes':{'Level':'88','Other':1}}),
('register_sensor',lambda a,o:{'type':'binary_sensor','name':'Focus','unique_id':'focus','state':False,'icon':'mdi:moon'}),
('register_sensor',lambda a,o:{'type':'sensor','name':'Off','unique_id':'off','state':'x','disabled':True}),
('update_sensor_states',lambda a,o:[{'type':'sensor','unique_id':'battery_level','state':87.5,'icon':'mdi:battery-80','attributes':{'Level':'87'}},{'type':'binary_sensor','unique_id':'focus','state':True},{'type':'sensor','unique_id':'off','state':'y'},{'type':'sensor','unique_id':'nope','state':1}]),
('update_sensor_states',lambda a,o:[{'type':'sensor','unique_id':'battery_level','state':None},{'type':'binary_sensor','unique_id':'focus','state':'unavailable'}]),
('register_sensor',lambda a,o:{'type':'sensor','name':'Off','unique_id':'off','state':'z','disabled':False}),('register_sensor',lambda a,o:{'type':'sensor','name':'Battery Level','unique_id':'battery_level','state':50,'disabled':True}),
('get_config',lambda a,o:None)]
out=[]
for S in (sys.argv[1:3],sys.argv[3:5]):
    c=ask(S,'/api/config'); a,o=c['latitude'],c['longitude']
    g=ask(S,'/api/mobile_app/registrations',{'app_id':'io.robbie.HomeAssistant','app_name':'Home Assistant','app_version':'2026.12.0','device_id':N,'device_name':N,'manufacturer':'Apple','model':'iPhone15,2','os_name':'iOS','os_version':'27.2','supports_encryption':False,'app_data':{}}); time.sleep(.6); log=[]
    for k,f in STEPS:
        d=f(a,o); r=ask(S,'/api/webhook/'+g['webhook_id'],{'type':k,**({'data':d} if d is not None else {})}); time.sleep(.25)
        if k=='get_config': r={'entities':{x.replace(N,'DEVICE'):y for x,y in r['entities'].items()},'keys':sorted(set(r)-{'cloudhook_url','remote_ui_url'})}
        st={}
        for e in ask(S,'/api/states'):
            i=e['entity_id']
            if not (T in i or i=='zone.home' or i.startswith('person.')): continue
            at=dict(e['attributes'])
            if i.startswith('person.'):
                if at.get('source','')!='device_tracker.'+T: continue
                i='person'; [at.pop(x,None) for x in('id','user_id','friendly_name','entity_picture')]; at['device_trackers']=['device_tracker.'+T] if 'device_tracker.'+T in at['device_trackers'] else []
            if i=='zone.home': at={x:([y for y in at[x] if T in y] if x=='device_trackers' else len(at[x])) for x in('persons','device_trackers')}
            for x,z in(('latitude',a),('longitude',o)):
                if at.get(x) is not None: at[x]=round(at[x]-z,4)
            st[i]=[e['state'],at]
        log.append((k,r,st))
    out.append(log)
bad=0
for n,(x,y) in enumerate(zip(*out)):
    if x==y: print('same',n,x[0]); continue
    bad+=1; print('DIFF',n,x[0]); 
    if x[1]!=y[1]: print('  answer real',json.dumps(x[1])[:300],'\n         ours',json.dumps(y[1])[:300])
    for i in sorted(set(x[2])|set(y[2])):
        if x[2].get(i)!=y[2].get(i): print('  ',i,'\n     real',json.dumps(x[2].get(i),sort_keys=True),'\n     ours',json.dumps(y[2].get(i),sort_keys=True))
print(bad,'different')
