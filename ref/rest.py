# The same requests to the reference and to Lava: status, kind of answer, and the shape of what is said. Usage: ref/rest.py BASE TOKEN ENTITY  BASE TOKEN ENTITY
import json,sys,urllib.request,urllib.parse,datetime as D
A,B=sys.argv[1:4],sys.argv[4:7]
now=D.datetime.now(D.timezone.utc); ago=(now-D.timedelta(hours=2)).isoformat(); q=urllib.parse.quote
L=[('GET','/api/'),('GET','/api/config'),('GET','/api/core/state'),('GET','/api/components'),('GET','/api/events'),('GET','/api/services'),('GET','/api/states/E'),('GET','/api/states/light.nope'),('GET','/api/states/bad'),
('GET',f'/api/history/period/{q(ago)}?filter_entity_id=E'),('GET',f'/api/history/period/{q(ago)}?filter_entity_id=E&minimal_response&no_attributes'),('GET','/api/history/period'),('GET','/api/history/period/nonsense?filter_entity_id=E'),('GET','/api/history/period?filter_entity_id=light.nope'),
('GET',f'/api/logbook/{q(ago)}?entity=E'),('GET','/api/logbook/nonsense'),('GET','/api/calendars'),('GET','/api/error_log'),('GET','/api/nothing'),('GET','/api/camera_proxy/camera.nope'),
('POST','/api/template',{'template':"{{ states('E') }} {{ 1+1 }}"}),('POST','/api/template',{'template':'{{ nope( }}'}),('POST','/api/template',{}),
('POST','/api/events/essai',{'a':1}),('POST','/api/events/essai',[1]),('POST','/api/services/homeassistant/nothing',{}),('POST','/api/services/nothing/nothing',{}),('POST','/api/services/persistent_notification/create',{'message':'x','notification_id':'t'}),('POST','/api/services/persistent_notification/dismiss',{'notification_id':'t'}),
('POST','/api/services/light/turn_on',{'entity_id':'light.nope'}),('POST','/api/services/persistent_notification/create',{}),
('POST','/api/states/sensor.essai_rest',{'state':'5','attributes':{'unit':'x'}}),('POST','/api/states/sensor.essai_rest',{'state':'6','attributes':{'unit':'y'}}),('POST','/api/states/sensor.essai_rest',{'attributes':{}}),('GET','/api/states/sensor.essai_rest'),('DELETE','/api/states/sensor.essai_rest'),('DELETE','/api/states/sensor.essai_rest'),
('POST','/api/config/core/check_config',{}),('POST','/api/intent/handle',{'name':'HassTurnOn'}),('BAD','/api/services/light/turn_on'),('NOAUTH','/api/states')]
def shape(x,d=0):
    if isinstance(x,dict): return '{'+','.join(f'{k}:{shape(x[k],d+1)}' for k in sorted(x)[:60])+'}' if d<4 and len(x)<60 else '{…}'
    if isinstance(x,list): return '['+(shape(x[0],d+1) if x else '')+']'
    return type(x).__name__.replace('int','n').replace('float','n')
def ask(S,m,p,b=None):
    h={'Authorization':'Bearer '+S[1],'Content-Type':'application/json'}; data=json.dumps(b).replace("'E'","'%s'"%S[2]).encode() if b is not None else None
    if m=='NOAUTH': h={}; m='GET'
    if m=='BAD': m='POST'; data=b'{nope'
    try: r=urllib.request.urlopen(urllib.request.Request(S[0]+p.replace('/E','/'+S[2]).replace('=E','='+S[2]),data,h,method=m),timeout=20)
    except urllib.error.HTTPError as e: r=e
    except Exception as e: return ('NO ANSWER',str(e),'','')
    t=r.read().decode('utf8','replace')
    try: v=json.loads(t)
    except ValueError: v=None
    return (r.status,(r.headers.get('content-type') or '').replace(' ',''),shape(v) if v is not None else 'text',t)
bad=0
for l in L:
    a,b=ask(A,*l),ask(B,*l)
    if a[:3]==b[:3]: print('same',a[0],*l[:2]); continue
    bad+=1; print('DIFF',*l,'\n   real',a[0],a[1],a[2][:260],a[3][:120].replace('\n',' '),'\n   ours',b[0],b[1],b[2][:260],b[3][:120].replace('\n',' '))
print(len(L),'asked,',bad,'different')
