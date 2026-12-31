// Templates and automations through a running server. node engine.mjs BASE TOKENFILE
import fs from 'node:fs'; const [B,T]=process.argv.slice(2); let bad=0; const ok=(n,c,x='')=>{if(!c)bad++;console.log((c?'ok   ':'FAIL ')+n,c?'':JSON.stringify(x))}
const a=(await (await fetch(B+'/auth/token',{method:'POST',body:new URLSearchParams({grant_type:'refresh_token',refresh_token:JSON.parse(fs.readFileSync(T)).refresh_token,client_id:process.env.CLIENT||B+'/'})})).json()).access_token
const ws=new WebSocket(B.replace('http','ws')+'/api/websocket'), subs={}, wait={}; let id=0
const send=(type,x={})=>new Promise(r=>{const i=++id;wait[i]=m=>r({...m,id:i});ws.send(JSON.stringify({id:i,type,...x}))}), sleep=t=>new Promise(r=>setTimeout(r,t))
await new Promise((y,n)=>{ws.onmessage=e=>{for(const m of [JSON.parse(e.data)].flat()){if(m.type==='auth_required')ws.send(JSON.stringify({type:'auth',access_token:a}));else if(m.type==='auth_ok')y();else if(m.type==='auth_invalid')n(new Error('auth'));else if(m.type==='event')(subs[m.id]??=[]).push(m.event);else wait[m.id]?.(m)}}})
const call=(s,data,target)=>send('call_service',{domain:s.split('.')[0],service:s.split('.')[1],service_data:data,target})
const L='light.lampe_d_essai'; await call('light.turn_off',{},{entity_id:L})
const t=await send('render_template',{template:`{{ states('${L}') }} {{ now().year }}`}); await sleep(80)
ok('template rendered',subs[t.id]?.at(-1)?.result===`off ${new Date().getFullYear()}`,subs[t.id]); await call('homeassistant.toggle',{},{entity_id:L}); await sleep(80)
ok('template follows the lamp',subs[t.id]?.length===2&&subs[t.id][1].result.startsWith('on'),subs[t.id])
ok('bad template refused',(await send('render_template',{template:'{{ 1 + }}'})).error?.code==='template_error')
const c=await send('subscribe_events',{}); const kinds=()=>(subs[c.id]??[]).map(e=>e.event_type+' '+(e.data.name??e.data.entity_id??e.data.service_data?.message??''))
await call('script.salon_cosy_on',{}); await sleep(700)
const calls=(subs[c.id]??[]).filter(e=>e.event_type==='call_service').map(e=>[Date.parse(e.time_fired),e.data.domain+'.'+e.data.service,e.data.service_data?.entity_id?.[0]])
ok('script runs its five steps',calls.map(x=>x[1]).join()==='script.salon_cosy_on,light.turn_on,light.turn_on,light.turn_off,light.turn_on',calls)
ok('with its pauses of 0.2 s',calls.length===5&&[calls[3][0]-calls[2][0],calls[4][0]-calls[3][0]].every(d=>d>=199&&d<240),calls)
await call('cover.close_cover',{entity_id:'cover.salon_haut_droite'}); await sleep(200)
ok('shutter automation wakes up',(subs[c.id]??[]).some(e=>e.event_type==='volets_fiables_demande'&&e.data.entities[0]==='cover.salon_haut_droite'),kinds())
ok('unknown action refused',(await call('nexiste.pas',{})).error?.code==='not_found')
const st=(await send('get_states')).result.filter(s=>/^(automation|script)\./.test(s.entity_id)); console.log(st.map(s=>s.entity_id+'='+s.state).join(' '))
ok('all automations and scripts there',st.length===(+process.env.COUNT||0),st.length); ws.close(); console.log(bad?bad+' FAILED':'all passed'); process.exit(bad?1:0)
