// Plays automations/scenario.json on the reference and records what its automations do, in automations/gold.json. About a minute.
import fs from 'node:fs'
import {access,url} from './token.mjs'
const dir=new URL('./automations/',import.meta.url), S=JSON.parse(fs.readFileSync(new URL('scenario.json',dir)))
const access_token=await access()
const H={authorization:`Bearer ${access_token}`,'content-type':'application/json'}, post=(p,b)=>fetch(url+p,{method:'POST',headers:H,body:JSON.stringify(b)}).then(async r=>{if(!r.ok)console.log(p,r.status,await r.text())})
const ws=new WebSocket(url.replace('http','ws')+'/api/websocket'), kinds=['call_service','logbook_entry','dit','jamais','echo','volets_fiables_demande','automation_triggered']; let t0, id=0
const seen=[]
await new Promise(ok=>{let left=kinds.length;ws.onmessage=e=>{const m=JSON.parse(e.data)
  if(m.type==='auth_required')ws.send(JSON.stringify({type:'auth',access_token})); if(m.type==='auth_ok')for(const k of kinds)ws.send(JSON.stringify({id:++id,type:'subscribe_events',event_type:k})); if(m.type==='result'&&--left===0)ok()
  if(m.type==='event'){const v=m.event; seen.push({t:Math.round(new Date(v.time_fired)-t0)/1000,kind:v.event_type,data:v.data})}}})
t0=Date.now()
await Promise.all([...S.steps.map(([t,a])=>new Promise(r=>setTimeout(async()=>{
  if(a.state)await post('/api/states/'+a.state,{state:a.to,attributes:a.attributes??{}}); else if(a.event)await post('/api/events/'+a.event,a.data); else await post('/api/services/'+a.call.replace('.','/'),a.data); r()},t*1000))),new Promise(r=>setTimeout(r,S.end*1000))])
ws.close(); fs.writeFileSync(new URL('gold.json',dir),JSON.stringify(seen,null,0).replace(/\},\{"t"/g,'},\n{"t"')); for(const s of seen)console.log(s.t,s.kind,JSON.stringify(s.data).slice(0,170))
