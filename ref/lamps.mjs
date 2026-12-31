// Lights the real lamps of the living room through Lava, asks each plug itself what it did, and puts everything back.
//   node lamps.mjs URL TOKENFILE DEVICES.json        It moves real things: only when the house agrees.
import fs from 'node:fs'; import crypto from 'node:crypto'
const [B,T,D]=process.argv.slice(2), gear=JSON.parse(fs.readFileSync(D)), token=JSON.parse(fs.readFileSync(T)).access_token, sleep=t=>new Promise(r=>setTimeout(r,t))
let bad=0; const ok=(n,c,x='')=>{if(!c)bad++;console.log((c?'ok   ':'FAIL ')+n,c?'':JSON.stringify(x))}
const plug=async p=>{for(let i=0;i<4;i++)try{const m=crypto.randomUUID().replaceAll('-',''),t=Math.floor(Date.now()/1000),r=await fetch(`http://${p.host}/config`,{method:'POST',signal:AbortSignal.timeout(4000),body:JSON.stringify({header:{messageId:m,namespace:'Appliance.System.All',method:'GET',payloadVersion:1,from:'/x',timestamp:t,timestampMs:0,sign:crypto.createHash('md5').update(m+p.key+t).digest('hex')},payload:{}})});return (await r.json()).payload.all.digest.togglex[0].onoff?'on':'off'}catch{await sleep(500)}return 'no answer'}
const ws=new WebSocket(B.replace('http','ws')+'/api/websocket'), wait={}, events=[]; let id=0
const send=(type,x={})=>new Promise(r=>{const i=++id;wait[i]=r;ws.send(JSON.stringify({id:i,type,...x}))})
await new Promise((y,n)=>{ws.onmessage=e=>{for(const m of [JSON.parse(e.data)].flat()){if(m.type==='auth_required')ws.send(JSON.stringify({type:'auth',access_token:token}));else if(m.type==='auth_ok')y();else if(m.type==='auth_invalid')n(new Error('auth'));else if(m.type==='event')events.push(m.event);else wait[m.id]?.(m)}}})
await send('subscribe_events',{event_type:'state_changed'})
const states=async()=>Object.fromEntries((await send('get_states')).result.map(s=>[s.entity_id,s])), used=gear.plugs.filter(p=>p.outlet), until=async(f,t=6000)=>{const s=performance.now();while(performance.now()-s<t){if(await f())return Math.round(performance.now()-s);await sleep(40)}return null}
const lampOf=p=>gear.mirrors.find(m=>m.source===p.outlet).entity, light=(s,e)=>send('call_service',{domain:'light',service:s,target:{entity_id:e}})
ok('every plug answered',await until(async()=>{const s=await states();return used.every(p=>['on','off'].includes(s[p.outlet].state))},15000)!==null)
const before={}; for(const p of used)before[p.name]=await plug(p); let s=await states()
ok('states as the plugs say',used.every(p=>s[p.outlet].state===before[p.name]&&s[lampOf(p)].state===before[p.name]),before)
for(const p of used){const e=lampOf(p), want=before[p.name]==='on'?'off':'on'; await light('toggle',e); const t=await until(async()=>(await states())[e].state===want); await sleep(300); const real=await plug(p)
  ok(`${p.name}: ${want}, ${t} ms`,t!==null&&real===want,{real}); await light('turn_'+before[p.name],e); await until(async()=>(await states())[e].state===before[p.name])}
const group=gear.groups.find(g=>g.entity.startsWith('light.')), members=group.members; events.length=0
await light('turn_on',group.entity); const t=await until(async()=>{const s=await states();return members.every(m=>s[m].state==='on')&&s[group.entity].state==='on'}); ok(`the group lights its ${members.length} lamps, ${t} ms`,t!==null)
const c=events.filter(e=>e.data.entity_id===group.entity||members.includes(e.data.entity_id)).map(e=>e.context.user_id); ok('all in the name of the one who asked',c.length>=members.length+1&&c.every(Boolean),c)
const inside=used.filter(p=>members.includes(lampOf(p))); ok('and the plugs agree',(await Promise.all(inside.map(plug))).every(x=>x==='on'))
await light('turn_off',group.entity); ok('the group is off',await until(async()=>(await states())[group.entity].state==='off')!==null)
for(const p of used)if(before[p.name]==='on')await light('turn_on',lampOf(p)); await sleep(1500); const after={}; for(const p of used)after[p.name]=await plug(p)
ok('everything as before',JSON.stringify(after)===JSON.stringify(before),{before,after}); s=await states()
console.log(gear.plugs.map(p=>`${p.name}: signal ${s[p.signal]?.state}, dnd ${s[p.dnd]?.state}, firmware ${s[p.firmware]?.state}`).join('\n')); ws.close(); console.log(bad?bad+' FAILED':'all passed'); process.exit(bad?1:0)
