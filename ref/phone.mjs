// Behaves like the iPhone app: encrypted webhook, local notification channel, confirmation. node phone.mjs BASE TOKENFILE
import fs from 'node:fs'; import nacl from 'tweetnacl'; const [B,T]=process.argv.slice(2); let bad=0; const ok=(n,c,x='')=>{if(!c)bad++;console.log((c?'ok   ':'FAIL ')+n,c?'':JSON.stringify(x))};
const client='https://home-assistant.io/iOS',rt=JSON.parse(fs.readFileSync(T)).refresh_token;
const a=(await (await fetch(B+'/auth/token',{method:'POST',body:new URLSearchParams({grant_type:'refresh_token',refresh_token:rt,client_id:client})})).json()).access_token,H={authorization:'Bearer '+a,'content-type':'application/json'};
const reg=(d,n)=>fetch(B+'/api/mobile_app/registrations',{method:'POST',headers:H,body:JSON.stringify({app_id:'io.robbie.HomeAssistant',app_name:'Home Assistant',app_version:'2026.12.0',device_id:d,device_name:n,manufacturer:'Apple',model:'iPhone15,2',os_name:'iOS',os_version:'27.2.1',supports_encryption:true,app_data:{push_url:'https://evil.example/push',push_token:'x'}})}).then(r=>r.json());
ok('registration refused without token',(await fetch(B+'/api/mobile_app/registrations',{method:'POST',body:'{}'})).status===401);
let r=await reg('ENC','iPhone de Zoé'); ok('secret given',r.secret?.length===64,r); const old=r.webhook_id; r=await reg('ENC','iPhone de Zoé'); ok('registering again changes the webhook',r.webhook_id!==old);
ok('old webhook is dead',(await (await fetch(B+'/api/webhook/'+old,{method:'POST',body:'{}'})).text())==='');
const key=Buffer.from(r.secret,'hex');
const hook=async(type,data,k=key)=>{const n=nacl.randomBytes(24),c=nacl.secretbox(Buffer.from(JSON.stringify(data)),n,k);const x=await (await fetch(B+'/api/webhook/'+r.webhook_id,{method:'POST',body:JSON.stringify({type,encrypted:true,encrypted_data:Buffer.concat([n,c]).toString('base64')})})).json();if(!x.encrypted)return x;const m=Buffer.from(x.encrypted_data,'base64');return JSON.parse(Buffer.from(nacl.secretbox.open(m.subarray(24),m.subarray(0,24),k)))};
const home=(await (await fetch(B+'/api/states/zone.home',{headers:H})).json()).attributes;
const cfg=await hook('get_config',{}); ok('encrypted get_config',cfg.version==='2026.12.4'&&cfg.instance_id&&cfg.hass_device_id,cfg);
ok('plain message refused',(await (await fetch(B+'/api/webhook/'+r.webhook_id,{method:'POST',body:'{"type":"get_config"}'})).json()).error?.code==='encryption_required');
ok('wrong key ignored',JSON.stringify(await hook('get_config',{},nacl.randomBytes(32)))==='{}');
await hook('register_sensor',{type:'binary_sensor',name:'Focus',unique_id:'focus',state:true,icon:'mdi:moon'}); await hook('update_location',{gps:[home.latitude+.0001,home.longitude],gps_accuracy:8,battery:55});
const st=async e=>(await fetch(B+'/api/states/'+e,{headers:H})).json();
ok('binary sensor',(await st('binary_sensor.iphone_de_zoe_focus')).state==='on'); ok('home',(await st('device_tracker.iphone_de_zoe')).state==='home'); ok('person follows',(await st('person.test')).state==='home');
await hook('update_location',{gps:[home.latitude+.05,home.longitude],gps_accuracy:8}); ok('left home',(await st('person.test')).state==='not_home');
const ws=new WebSocket(B.replace('http','ws')+'/api/websocket'),got=[]; let id=0; const say=(type,x={})=>{ws.send(JSON.stringify({id:++id,type,...x}));return id}; const until=async(f,ms=2000)=>{for(let t=0;t<ms;t+=20){const m=got.find(f);if(m)return m;await new Promise(r=>setTimeout(r,20))}};
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.type==='auth_required')ws.send(JSON.stringify({type:'auth',access_token:a}));got.push(m)}; ok('websocket auth',await until(m=>m.type==='auth_ok'));
const ch=say('mobile_app/push_notification_channel',{webhook_id:r.webhook_id,support_confirm:true}),en=say('subscribe_entities'),ev=say('subscribe_events',{event_type:'mobile_app_notification_action'}); await until(m=>m.id===ev);
say('call_service',{domain:'notify',service:'mobile_app_iphone_de_zoe',service_data:{title:'T',message:'été ✓',data:{actions:[{action:'A',title:'Oui'}]}}});
const p=await until(m=>m.id===ch&&m.type==='event'); ok('local notification',p?.event.message==='été ✓'&&p.event.data.actions[0].action==='A'&&p.event.hass_confirm_id,p);
const cf=say('mobile_app/push_notification_confirm',{webhook_id:r.webhook_id,confirm_id:p?.event.hass_confirm_id}); ok('confirmed',(await until(m=>m.id===cf))?.success);
await hook('fire_event',{event_type:'mobile_app_notification_action',event_data:{action:'A'}}); ok('button in a notification',(await until(m=>m.id===ev&&m.type==='event'))?.event.data.action==='A');
await (async()=>{const o=say('call_service',{domain:'light',service:'turn_off',target:{entity_id:'light.lampe_d_essai'}});await until(m=>m.id===o);got.length=0})();
say('call_service',{domain:'light',service:'turn_on',service_data:{brightness_pct:50},target:{entity_id:['light.lampe_d_essai']}}); const c=await until(m=>m.id===en&&m.event?.c?.['light.lampe_d_essai']); ok('lamp change is announced',c?.event.c['light.lampe_d_essai']['+'].a.brightness===128,c);
const nx=say('call_service',{domain:'nope',service:'x'}); ok('unknown service',(await until(m=>m.id===nx))?.error?.code==='not_found');
const w2=new WebSocket(B.replace('http','ws')+'/api/websocket'); const inv=await new Promise(r=>{w2.onmessage=e=>{const m=JSON.parse(e.data);if(m.type==='auth_required')w2.send('{"type":"auth","access_token":"nope"}');else r(m)}}); ok('bad token refused',inv.type==='auth_invalid');
for(const u of ['/static/../../data/state.json','/static/%2e%2e/%2e%2e/data/state.json','/frontend_latest/..%2f..%2fdata/state.json']){const x=await new Promise(async r=>{const u0=new URL(B),tls=u0.protocol==='https:';const net=await import(tls?'node:tls':'node:net');const s=net.connect({port:u0.port,host:u0.hostname,servername:u0.hostname},()=>s.write(`GET ${u} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n`));let d='';s.on('data',y=>d+=y);s.on('close',()=>r(d))});ok('no way out of the web folder '+u,x.startsWith('HTTP/1.1 404'),x.slice(0,80))}
console.log(bad?bad+' FAILED':'all passed'); process.exit(bad?1:0)
