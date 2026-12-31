// Follows the logbook and the history of a lamp while things happen, then asks for the same past.
//   node live.mjs gold               the reference, writes live-gold.json
//   node live.mjs URL TOKENFILE      Lava, with the automations of ref/automations; compares
import fs from 'node:fs'; import {access,url as ref} from './token.mjs'
const gold=process.argv[2]==='gold', B=gold?ref:process.argv[2], lamp=gold?'light.ceiling_lights':'light.lampe_d_essai', file=new URL('./live-gold.json',import.meta.url)
const token=gold?await access():JSON.parse(fs.readFileSync(process.argv[3])).access_token, sleep=t=>new Promise(r=>setTimeout(r,t))
const ws=new WebSocket(B.replace('http','ws')+'/api/websocket'), subs={}, wait={}; let id=0
const send=(type,x={})=>new Promise(r=>{const i=++id;wait[i]=m=>r({...m,id:i});ws.send(JSON.stringify({id:i,type,...x}))})
await new Promise((y,n)=>{ws.onmessage=e=>{for(const m of [JSON.parse(e.data)].flat()){if(m.type==='auth_required')ws.send(JSON.stringify({type:'auth',access_token:token}));else if(m.type==='auth_ok')y();else if(m.type==='auth_invalid')n(new Error('auth'));else if(m.type==='event')(subs[m.id]??=[]).push(m.event);else wait[m.id]?.(m)}}})
const light=(s,d={})=>send('call_service',{domain:'light',service:s,service_data:d,target:{entity_id:lamp}}), ids=[lamp,'automation.soi','automation.langue']
await light('turn_off'); await sleep(1500); const from=new Date().toISOString()
const all=await send('logbook/event_stream',{start_time:from}), some=await send('logbook/event_stream',{start_time:from,entity_ids:ids}), past=await send('history/stream',{start_time:from,entity_ids:[lamp],minimal_response:true}), whole=await send('history/stream',{start_time:from,entity_ids:[lamp],minimal_response:false,significant_changes_only:false,no_attributes:true})
await sleep(600); await light('turn_on',{brightness:120}); await sleep(200); await light('turn_on',{brightness:30}); await sleep(200); await light('turn_on',{brightness:30}); await sleep(200); await light('turn_off'); await sleep(200)
await send('fire_event',{event_type:'essai',event_data:{quoi:'soi'}}); await sleep(900); await send('fire_event',{event_type:'essai',event_data:{quoi:'langue'}}); await sleep(1500)
await send('call_service',{domain:'logbook',service:'log',service_data:{name:'Essai',message:'avec entité',entity_id:lamp}}); await sleep(1500)
if(gold)await sleep(6000) // it writes every five seconds
const to=new Date().toISOString(), ask={start_time:from,end_time:to}
const clean=x=>JSON.parse(JSON.stringify(x,(k,v)=>['when','lu','lc','start_time','end_time'].includes(k)?typeof v:['context_id','context_user_id','run_id'].includes(k)?'…':v).replaceAll(lamp,'LAMP'))
// Between the two servers only what concerns these entities compares: each has a life of its own.
const mine=l=>clean(l).filter(e=>['LAMP','automation.soi','automation.langue'].includes(e.entity_id))
const attrs=o=>JSON.parse(JSON.stringify(o,(k,v)=>k==='a'?Object.keys(v).length>0:v))
const flat=s=>mine(subs[s.id].flatMap(e=>e.events)), states=s=>subs[s.id].flatMap(e=>attrs(clean(e.states))?.LAMP??[])
const out={first:clean(Object.keys(subs[all.id][0]).sort()),firstHistory:Object.keys(subs[past.id][0]).sort(),all:flat(all),some:flat(some),past:states(past),whole:states(whole),
  asked:mine((await send('logbook/get_events',ask)).result),askedSome:mine((await send('logbook/get_events',{...ask,entity_ids:ids})).result)}
ws.close()
if(gold){fs.writeFileSync(file,JSON.stringify(out,null,1));console.log(JSON.stringify(out,null,1))}
else{const want=JSON.parse(fs.readFileSync(file)), same=(a,b)=>{const s=x=>JSON.stringify(x,(k,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).sort()):v);return s(a)===s(b)}; let bad=0
  for(const k in want){if(Array.isArray(want[k])&&typeof want[k][0]==='object'){const n=Math.max(want[k].length,out[k].length);let first=0;for(let i=0;i<n;i++)if(!same(want[k][i],out[k][i])&&!first++){bad++;console.log('FAIL',k,i,'\n  reference',JSON.stringify(want[k][i]),'\n  lava    ',JSON.stringify(out[k][i]))}; if(!first)console.log('ok  ',k,n)}
    else if(!same(want[k],out[k])){bad++;console.log('FAIL',k,want[k],out[k])} else console.log('ok  ',k)}; process.exitCode=bad?1:0}
