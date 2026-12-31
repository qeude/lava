// Asks the reference Home Assistant to render every template of templates/cases.json; writes templates/gold.json.
// node ref/templates.mjs   (lava-ref running)
import fs from 'node:fs'
import {access,url} from './token.mjs'
const dir=new URL('./templates/',import.meta.url), cases=JSON.parse(fs.readFileSync(new URL('cases.json',dir)))
const access_token=await access()
const H={authorization:`Bearer ${access_token}`,'content-type':'application/json'}
for(const s of cases.states){const r=await fetch(`${url}/api/states/${s.entity_id}`,{method:'POST',headers:H,body:JSON.stringify(s)});if(!r.ok)throw new Error(`${s.entity_id}: ${r.status}`)}
const ws=new WebSocket(url.replace('http','ws')+'/api/websocket'), wait=new Map(); let id=0
await new Promise((ok,no)=>{ws.onmessage=e=>{const m=JSON.parse(e.data)
  if(m.type==='auth_required')ws.send(JSON.stringify({type:'auth',access_token})); else if(m.type==='auth_ok')ok(); else if(m.type==='auth_invalid')no(new Error('token'))
  else if(wait.has(m.id)){ if(m.type==='event'){wait.get(m.id)(m.event.error!==undefined?{error:m.event.error}:{result:m.event.result});wait.delete(m.id)} else if(!m.success){wait.get(m.id)({error:m.error.message});wait.delete(m.id)} } }})
const gold=[]
for(const c of cases.templates){const [template,variables]=Array.isArray(c)?c:[c]
  const n=++id, p=new Promise(r=>{wait.set(n,r);setTimeout(()=>r({error:'no answer'}),4000)})
  ws.send(JSON.stringify({id:n,type:'render_template',template,variables:{...cases.variables,...variables},report_errors:true})); gold.push({template,variables:variables??{},...await p})}
ws.close(); fs.writeFileSync(new URL('gold.json',dir),JSON.stringify({states:cases.states,variables:cases.variables,gold},null,1))
for(const g of gold)console.log(JSON.stringify(g.template).slice(0,100),'=>',g.error?'ERR '+g.error.slice(0,90):JSON.stringify(g.result))
