// Asks a server every question of real/history/asks.json. node history.mjs gold            (the reference, writes gold.json)
//                                                     node history.mjs URL TOKENFILE  (Lava, compares with gold.json)
import fs from 'node:fs'
import {access,url as ref} from './token.mjs'
const dir=new URL('./real/history/',import.meta.url), read=n=>JSON.parse(fs.readFileSync(new URL(n,dir)))
const gold=process.argv[2]==='gold', base=gold?ref:process.argv[2], asks=read('asks.json')
const token=gold?await access():JSON.parse(fs.readFileSync(process.argv[3])).access_token
if(gold)for(const s of read('entities.json')){const r=await fetch(`${base}/api/states/${s.entity_id}`,{method:'POST',headers:{authorization:`Bearer ${token}`},body:JSON.stringify(s)});if(!r.ok)console.log('state',s.entity_id,r.status)}
const ws=new WebSocket(base.replace('http','ws')+'/api/websocket'), wait=new Map(); let id=0
await new Promise((ok,no)=>{ws.onmessage=e=>{for(const m of [JSON.parse(e.data)].flat()){
  if(m.type==='auth_required')ws.send(JSON.stringify({type:'auth',access_token:token})); else if(m.type==='auth_ok')ok(); else if(m.type==='auth_invalid')no(new Error('token')); else wait.get(m.id)?.(m)}}})
const answers=[], ms=[]
for(const a of asks){const n=++id, at=performance.now(); answers.push(await new Promise(r=>{const t=setTimeout(()=>r({error:'no answer'}),15000), done=x=>{clearTimeout(t);wait.delete(n);r(x)}
  wait.set(n,m=>{if(m.type==='event')done({event:m.event});else if(!m.success)done({error:m.error});else if(a.type!=='history/stream')done({result:m.result})}); ws.send(JSON.stringify({id:n,...a}))})); ms.push(performance.now()-at)}
ws.close()
if(process.env.SLOW)asks.forEach((a,i)=>{if(ms[i]>150)console.log(i,Math.round(ms[i]),'ms',JSON.stringify(answers[i]).length,JSON.stringify(a).replace(/"statistic_ids":\[[^\]]*\],/,'').slice(0,200))}); const by={}; asks.forEach((a,i)=>{(by[a.type]??=[]).push(ms[i])}); for(const k in by)console.log(k,by[k].length,'slowest',Math.round(Math.max(...by[k])),'ms')
if(gold){fs.writeFileSync(new URL('gold.json',dir),JSON.stringify(answers));const e={}; answers.forEach(a=>{if(a.error){const s=JSON.stringify(a.error).slice(0,140);e[s]=(e[s]??0)+1}});console.log('errors',e)}
else{const want=read('gold.json'), near=(a,b)=>a===b||Math.abs(a-b)<=1e-9*Math.max(Math.abs(a),Math.abs(b))
  const diff=(a,b,p)=>{if(typeof a==='number'&&typeof b==='number')return near(a,b)?null:`${p}: ${a} / ${b}`; if(a===null||b===null||typeof a!=='object'||typeof b!=='object')return a===b?null:`${p}: ${JSON.stringify(a)?.slice(0,150)} / ${JSON.stringify(b)?.slice(0,150)}`
    if(Array.isArray(a)&&a.length!==b.length)return `${p}: ${a.length} / ${b.length} items`; for(const k of new Set([...Object.keys(a),...Object.keys(b)])){const d=diff(a[k],b[k],`${p}.${k}`);if(d)return d} return null}
  // The reference has demo sensors of its own, and no order in its lists of statistics.
  const {DatabaseSync}=await import('node:sqlite'), old=new DatabaseSync(new URL('./real/history.db',import.meta.url).pathname,{readOnly:true}).prepare('select statistic_id from statistics_meta').all()
  const known=new Set([...read('entities.json').map(e=>e.entity_id),...old.map(r=>r.statistic_id)]), tidy=(a,x)=>/list_statistic_ids|get_statistics_metadata/.test(a.type)&&x.result?{result:x.result.filter(r=>known.has(r.statistic_id)).sort((p,q)=>p.statistic_id<q.statistic_id?-1:1)}:x
  let bad=0; const seen={}; asks.forEach((a,i)=>{const d=diff(tidy(a,want[i]),tidy(a,answers[i]),''); if(d){bad++; if((seen[a.type]=(seen[a.type]??0)+1)<=4)console.log('FAIL',i,JSON.stringify(a).slice(0,170),'\n    reference / lava',d.slice(0,420))}})
  console.log(`${asks.length-bad}/${asks.length} the same`)}
